#include "frayxel_rt_d3d11.h"
#include "d3d11_batch.h"
#include "phase_times.h"
#include <array>
#include <exception>
#include <d3d11_1.h>
#include <cmath>
#include <cstdio>
#include <memory>
#include <utility>

using Microsoft::WRL::ComPtr;
using fxphase::Stage;

struct FxRtStream11 {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> immediate;
    std::unique_ptr<FxContext, decltype(&fxDestroy)> gpu{nullptr, fxDestroy};
    std::array<float, 121> weights{};
    bool model = false, pixelArt = false, valid = false, timed = false;
    ComPtr<ID3D11Texture2D> snapshot, spare;
    ComPtr<ID3D11ShaderResourceView> previous, older;
    bool cached = false;
    uint64_t olderId = 0;
    DXGI_FORMAT format = DXGI_FORMAT_UNKNOWN;
    UINT width = 0, height = 0;
    uint64_t id = 0, timestamp = 0;

    struct Sample {
        fx11::Queries queries;
        FxRtResult11 batch{};
        Stage stage{};
    };
    std::array<Sample, 8> ring;
    size_t head = 0, pending = 0;
    struct Cut {
        ComPtr<ID3D11Texture2D> staging;
        uint64_t previous, current;
    };
    std::array<Cut, 8> cuts{};
    size_t cutHead = 0, cutPending = 0;
};

namespace {
thread_local char diagnostic[512];

int32_t fail(int32_t status, const char* message) noexcept {
    std::snprintf(diagnostic, sizeof diagnostic, "%s", message);
    return status;
}

int32_t failure(ID3D11Device* device, const char* message) noexcept {
    const HRESULT reason = device ? device->GetDeviceRemovedReason() : S_OK;
    if (FAILED(reason)) {
        std::snprintf(diagnostic, sizeof diagnostic, "Device removed (0x%08lX): %s", (unsigned long)reason, message);
        return FXRT_DEVICE_LOST;
    }
    return fail(FXRT_FAILED, message);
}

template<class T> bool fits(const T* ptr) {
    return ptr && ptr->structSize >= sizeof(T);
}

int32_t getCaps(ID3D11Device* d, FxRtCaps11* caps) {
    if (!fits(caps) || !d) return fail(FXRT_INVALID, "Expected device and FxRtCaps11");
    *caps = {sizeof(*caps), 0, 0, 0};
    if (FAILED(d->GetDeviceRemovedReason())) return failure(d, "Device unavailable");
    if (d->GetFeatureLevel() < D3D_FEATURE_LEVEL_11_0)
        return fail(FXRT_UNSUPPORTED, "Requires feature level 11.0");
    if (d->GetCreationFlags() & D3D11_CREATE_DEVICE_SINGLETHREADED) {
        ComPtr<ID3D11Device1> d1;
        if (FAILED(d->QueryInterface(IID_PPV_ARGS(&d1))))
            return fail(FXRT_UNSUPPORTED, "Single-threaded device requires D3D11.1");
    }
    caps->flags = FXRT_CAP_FLOW | FXRT_CAP_MODEL_2X | FXRT_CAP_SELECT | FXRT_CAP_SCRGB | FXRT_CAP_HDR10_PQ | FXRT_CAP_PHASES;
    caps->flags |= FXRT_CAP_CACHED_FLOW | FXRT_CAP_PREPARE | FXRT_CAP_SCENE_CUT | FXRT_CAP_SKIP_TIMING;
    if (fx11::supportsCompactLuma(d)) caps->flags |= FXRT_CAP_BALANCED;
    D3D11_QUERY_DESC desc{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
    ComPtr<ID3D11Query> clock, stamp;
    if (SUCCEEDED(d->CreateQuery(&desc, &clock))) {
        desc.Query = D3D11_QUERY_TIMESTAMP;
        if (SUCCEEDED(d->CreateQuery(&desc, &stamp))) caps->flags |= FXRT_CAP_TIMING;
    }
    caps->maxFlowMultiplier = FX_MAX_FLOW_MULTIPLIER;
    caps->maxModelMultiplier = 2;
    return FXRT_OK;
}

int32_t create(ID3D11Device* d, const FxRtConfig11* c, FxRtStream11** result) try {
    if (result) *result = nullptr;
    constexpr unsigned hdr = FXRT_SCRGB | FXRT_HDR10_PQ;
    constexpr unsigned flowOptions = FXRT_HALF_FLOW | FXRT_WIDE_MOTION | FXRT_PIXEL_ART | hdr;
    if (!result || !fits(c) || !d || c->algorithm > FXRT_MODEL_2X ||
        c->shaderVariant > FXRT_BALANCED || c->lumaMode > FX_LUMA_MIXED ||
        (c->options & ~(flowOptions | FXRT_TIMING | FXRT_BGRA_OUTPUT)))
        return fail(FXRT_INVALID, "Invalid stream config, device or destination");
    if (c->options & FXRT_BGRA_OUTPUT)
        return fail(FXRT_UNSUPPORTED, "FXRT_BGRA_OUTPUT is Vulkan only");
    if ((c->options & hdr) == hdr || ((c->options & hdr) && (c->options & FXRT_PIXEL_ART)))
        return fail(FXRT_INVALID, "Conflicting color modes or HDR pixel art");
    const unsigned color = c->options & FXRT_SCRGB ? FX_COLOR_SCRGB :
                           c->options & FXRT_HDR10_PQ ? FX_COLOR_HDR10_PQ : FX_COLOR_SDR;
    const bool model = c->algorithm == FXRT_MODEL_2X;
    const bool balanced = c->shaderVariant == FXRT_BALANCED;
    if (balanced && (model || c->lumaMode || (c->options & (FXRT_HALF_FLOW | FXRT_PIXEL_ART))))
        return fail(FXRT_UNSUPPORTED, "Balanced requires full-resolution flow and default luma mode");
    if (model ? (!c->weights || c->weightCount != 121 || (c->options & flowOptions))
              : (c->weights || c->weightCount))
        return fail(FXRT_INVALID, "Model needs 121 weights and no flow options; flow takes no weights");
    FxRtCaps11 caps{sizeof(caps)};
    int32_t status = getCaps(d, &caps);
    if (status) return status;
    auto s = std::make_unique<FxRtStream11>();
    s->device = d;
    d->GetImmediateContext(&s->immediate);
    s->model = model;
    s->pixelArt = !!(c->options & FXRT_PIXEL_ART);
    if (model) {
        for (size_t i = 0; i < s->weights.size(); ++i) {
            if (!std::isfinite(c->weights[i])) return fail(FXRT_INVALID, "Non-finite model weight");
            s->weights[i] = c->weights[i];
        }
    }
    const auto* shader = c->shaderVariant == FXRT_PERFORMANCE ? FX_SHADER_PERFORMANCE : FX_SHADER_STANDARD;
    s->gpu.reset(fxCreateD3D11Ex(shader, d, color));
    auto* gpu = s->gpu.get();
    if (!gpu || fxSetLumaMode(gpu, c->lumaMode) ||
        fxSetHalfFlow(gpu, !!(c->options & FXRT_HALF_FLOW)) ||
        ((c->options & FXRT_WIDE_MOTION) && fxSetWideMotion(gpu, 1)) ||
        fxSetPixelArt(gpu, !!(c->options & FXRT_PIXEL_ART)))
        return failure(d, fxLastError());
    const bool compactHalf = c->shaderVariant == FXRT_PERFORMANCE && (c->options & FXRT_HALF_FLOW) &&
                             !c->lumaMode && !s->pixelArt;
    if (color == FX_COLOR_SDR && (balanced || compactHalf)) {
        // Existing performance callers can still use FP16 on older devices.
        if (!fx11::enableCompactLuma(gpu) && balanced)
            return fail(FXRT_UNSUPPORTED, "Balanced luminance unavailable on this device");
    }
    s->timed = (c->options & FXRT_TIMING) != 0;
    if (s->timed) {
        if (!(caps.flags & FXRT_CAP_TIMING)) return fail(FXRT_UNSUPPORTED, "GPU timestamps unavailable");
        for (auto& sample : s->ring) {
            auto& q = sample.queries;
            D3D11_QUERY_DESC desc{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
            if (FAILED(d->CreateQuery(&desc, &q.disjoint))) return failure(d, "Cannot create clock query");
            desc.Query = D3D11_QUERY_TIMESTAMP;
            for (auto* stamp : {q.start.GetAddressOf(), q.flowEnd.GetAddressOf(), q.end.GetAddressOf()})
                if (FAILED(d->CreateQuery(&desc, stamp)))
                    return failure(d, "Cannot create timestamp");
        }
    }
    *result = s.release();
    return FXRT_OK;
} catch (const std::exception& e) {
    return failure(d, e.what());
} catch (...) {
    return failure(d, "Stream creation failed");
}

int32_t queryFormat(FxRtStream11* s, uint32_t format, uint32_t* flags) {
    if (flags) *flags = 0;
    if (!s || !flags) return fail(FXRT_INVALID, "Expected stream and format flags");
    return fxQueryFormatD3D11(s->gpu.get(), format, flags) ? failure(s->device.Get(), fxLastError()) : FXRT_OK;
}

int32_t allocateHistory(FxRtStream11* s, UINT width, UINT height, DXGI_FORMAT format, bool spare = false) {
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = width;
    desc.Height = height;
    desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
    desc.Format = format;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11Texture2D> next;
    ComPtr<ID3D11ShaderResourceView> srv;
    if (FAILED(s->device->CreateTexture2D(&desc, nullptr, &next)) ||
        FAILED(s->device->CreateShaderResourceView(next.Get(), nullptr, &srv)))
        return failure(s->device.Get(), "History texture allocation failed");
    if (spare) {
        s->spare = std::move(next);
        s->older = std::move(srv);
        return FXRT_OK;
    }
    s->spare.Reset();
    s->older.Reset();
    s->snapshot = std::move(next);
    s->previous = std::move(srv);
    s->format = format;
    s->width = width;
    s->height = height;
    return FXRT_OK;
}

int32_t submitBatch11(FxRtStream11* s, const FxRtInput11* in, FxRtResult11* out, const float* times,
                      Stage stage = Stage::Batch) try {
    if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult11");
    *out = {sizeof(*out), 0, 0, 0};
    const bool compose = stage == Stage::Compose;
    const bool estimate = stage == Stage::Estimate;
    if (s && stage != Stage::Batch && (s->model || s->pixelArt))
        return fail(FXRT_UNSUPPORTED, "Cached flow requires FLOW without pixel art");
    constexpr UINT validFlags = FXRT_RESET_BEFORE | FXRT_SKIP_TIMING | FXRT_READ_SCENE_CUT;
    if (!s || !fits(in) || !in->current || (in->flags & ~validFlags) ||
        in->multiplier < 2 || in->multiplier > (s->model ? 2u : FX_MAX_FLOW_MULTIPLIER) ||
        in->outputMask >= (1u << (in->multiplier - 1)))
        return fail(FXRT_INVALID, "Invalid stream, input, flags, multiplier or mask");
    for (unsigned i = 0; i < FX_MAX_OUTPUTS; ++i)
        if (bool(in->outputs[i]) != bool(in->outputMask & (1u << i)))
            return fail(FXRT_INVALID, "Output pointers must match outputMask");

    auto* d = s->device.Get();
    if (FAILED(d->GetDeviceRemovedReason())) {
        s->valid = false;
        return failure(d, "Device unavailable");
    }
    ComPtr<ID3D11Device> owner;
    in->current->GetDevice(&owner);
    D3D11_SHADER_RESOURCE_VIEW_DESC view{};
    in->current->GetDesc(&view);
    if (owner.Get() != d || view.ViewDimension != D3D11_SRV_DIMENSION_TEXTURE2D ||
        view.Texture2D.MostDetailedMip)
        return fail(FXRT_INVALID, "Expected mip-0 Texture2D on stream device");
    UINT support = 0;
    if (queryFormat(s, view.Format, &support) || !(support & FX_SDR_INPUT))
        return fail(FXRT_UNSUPPORTED, "Input format unsupported for this stream");
    ComPtr<ID3D11Resource> source;
    ComPtr<ID3D11Texture2D> texture;
    in->current->GetResource(&source);
    if (FAILED(source.As(&texture))) return fail(FXRT_INVALID, "Expected Texture2D");
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    if (desc.ArraySize != 1 || desc.SampleDesc.Count != 1 || desc.Width < 32 || desc.Height < 32)
        return fail(FXRT_INVALID, "Expected single-sample texture at least 32x32");

    const bool resize = desc.Width != s->width || desc.Height != s->height || view.Format != s->format;
    const bool warm = !s->valid || resize || (in->flags & FXRT_RESET_BEFORE) ||
                      (in->timestampNs && s->timestamp && in->timestampNs <= s->timestamp);
    const auto previousId = compose ? s->olderId : warm ? 0 : s->id;
    if (estimate && !warm && !s->spare) {
        if (auto rc = allocateHistory(s, desc.Width, desc.Height, view.Format, true)) return rc;
    }
    if (in->outputMask || (estimate && !warm)) {
        auto& sample = s->ring[(s->head + s->pending) % s->ring.size()];
        auto* timing = s->timed && !warm && !(in->flags & FXRT_SKIP_TIMING) &&
                       s->pending < s->ring.size() ? &sample.queries : nullptr;
        FxRtStream11::Cut* cut = nullptr;
        if (!warm && (in->flags & FXRT_READ_SCENE_CUT) && s->cutPending < s->cuts.size()) {
            cut = &s->cuts[(s->cutHead + s->cutPending) % s->cuts.size()];
            if (!cut->staging) {
                D3D11_TEXTURE2D_DESC staging{};
                fx11::sceneCut(s->gpu.get())->GetDesc(&staging);
                staging.Usage = D3D11_USAGE_STAGING;
                staging.BindFlags = 0;
                staging.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
                if (FAILED(d->CreateTexture2D(&staging, nullptr, &cut->staging)))
                    return failure(d, "Cannot allocate scene cut readback");
            }
        }
        // On warmup validate both bindings against the new image, without dispatch.
        int rc = fx11::submitBatch(s->gpu.get(),
            compose ? s->older.Get() : warm ? in->current : s->previous.Get(), in->current,
            s->model ? s->weights.data() : nullptr, in->multiplier, in->outputs,
            in->multiplier - 1, true, warm, timing, times, stage);
        if (rc == fx11::invalidBatch) return fail(FXRT_INVALID, fxLastError());
        if (rc) {
            s->valid = false;
            return failure(d, fxLastError());
        }
        if (cut) {
            s->immediate->CopyResource(cut->staging.Get(), fx11::sceneCut(s->gpu.get()));
            cut->previous = previousId;
            cut->current = in->frameId;
            ++s->cutPending;
        }
        if (timing) {
            sample.batch = {sizeof(FxRtResult11), in->outputMask, previousId, in->frameId};
            sample.stage = stage;
            ++s->pending;
        }
    }
    if (compose) {
        *out = {sizeof(*out), in->outputMask, previousId, s->id};
        return FXRT_OK;
    }
    if (resize) {
        if (auto rc = allocateHistory(s, desc.Width, desc.Height, view.Format)) {
            s->valid = false;
            return rc;
        }
    }
    s->cached = estimate && !warm;
    if (s->cached) {
        s->olderId = previousId;
        s->spare.Swap(s->snapshot);
        s->older.Swap(s->previous);
    }
    // Ordered after GPU dispatch on the same immediate context. This
    // freezes B even if the host overwrites its input texture next frame.
    s->immediate->CopySubresourceRegion(s->snapshot.Get(), 0, 0, 0, 0, source.Get(), 0, nullptr);
    if (FAILED(d->GetDeviceRemovedReason())) {
        s->valid = false;
        return failure(d, "History copy failed");
    }
    s->id = in->frameId;
    s->timestamp = in->timestampNs;
    s->valid = true;
    *out = {sizeof(*out), warm ? 0u : in->outputMask, previousId, s->id};
    return warm ? FXRT_WARMUP : (estimate || in->outputMask) ? FXRT_OK : FXRT_HISTORY_ONLY;
} catch (const std::exception& e) {
    if (s) s->valid = false;
    return failure(s ? s->device.Get() : nullptr, e.what());
} catch (...) {
    if (s) s->valid = false;
    return failure(s ? s->device.Get() : nullptr, "Frame submission failed");
}

int32_t submit(FxRtStream11* s, const FxRtInput11* in, FxRtResult11* out) {
    return submitBatch11(s, in, out, nullptr);
}

int32_t pollTiming(FxRtStream11* s, FxRtTiming11* out) {
    if (!s || !fits(out)) return fail(FXRT_INVALID, "Expected stream and FxRtTiming11");
    *out = {sizeof(*out)};
    if (!s->timed) return fail(FXRT_UNSUPPORTED, "Enable FXRT_TIMING at creation");
    while (s->pending) {
        auto& sample = s->ring[s->head];
        auto& q = sample.queries;
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        UINT64 a = 0, b = 0, c = 0;
        auto read = [&](ID3D11Query* query, auto& value) {
            return s->immediate->GetData(query, &value, sizeof(value), D3D11_ASYNC_GETDATA_DONOTFLUSH);
        };
        HRESULT hr = read(q.disjoint.Get(), clock);
        if (hr == S_OK) hr = read(q.start.Get(), a);
        if (hr == S_OK) hr = read(q.flowEnd.Get(), b);
        if (hr == S_OK) hr = read(q.end.Get(), c);
        if (hr == S_FALSE) return FXRT_NOT_READY;
        s->head = (s->head + 1) % s->ring.size();
        --s->pending;
        if (FAILED(hr)) return failure(s->device.Get(), "Failed to read GPU timing");
        if (clock.Disjoint || !clock.Frequency || b < a || c < b) continue;
        const double ms = 1000.0 / double(clock.Frequency);
        const auto& r = sample.batch;
        *out = {sizeof(*out), r.validMask, r.previousId, r.currentId,
                sample.stage == Stage::Compose ? 0 : double(b-a)*ms,
                sample.stage == Stage::Estimate ? 0 : double(c-b)*ms};
        return FXRT_OK;
    }
    return FXRT_NOT_READY;
}
} // namespace

int32_t fxPrepareD3D11(FxRtStream11* s, UINT width, UINT height, UINT format) try {
    if (!s || width < 32 || height < 32 || width > 16384 || height > 16384)
        return fail(FXRT_INVALID, "Expected a stream and dimensions in [32,16384]");
    UINT flags = 0;
    if (queryFormat(s, format, &flags) || !(flags & FX_SDR_INPUT))
        return fail(FXRT_UNSUPPORTED, "Unsupported preparation input format");
    if (s->valid && s->cached && (s->width != width || s->height != height))
        return FXRT_NOT_READY; // resizing scratch would destroy a live motion field
    fx11::prepare(s->gpu.get(), width, height, !s->model);
    // Never replace a live previous frame, even when preparing a different size.
    if (!s->valid && (s->width != width || s->height != height || s->format != DXGI_FORMAT(format)))
        return allocateHistory(s, width, height, DXGI_FORMAT(format));
    return FXRT_OK;
} catch (const std::exception& e) {
    return failure(s->device.Get(), e.what());
} catch (...) {
    return failure(s->device.Get(), "Resource preparation failed");
}

int32_t fxPollSceneCutD3D11(FxRtStream11* s, FxRtSceneCut11* out) {
    if (!s || !fits(out)) return fail(FXRT_INVALID, "Expected stream and scene cut result");
    *out = {sizeof(*out)};
    if (!s->cutPending) return FXRT_NOT_READY;
    auto& cut = s->cuts[s->cutHead];
    D3D11_MAPPED_SUBRESOURCE mapped{};
    HRESULT hr = s->immediate->Map(cut.staging.Get(), 0, D3D11_MAP_READ, D3D11_MAP_FLAG_DO_NOT_WAIT, &mapped);
    if (hr == DXGI_ERROR_WAS_STILL_DRAWING) return FXRT_NOT_READY;
    if (FAILED(hr)) return failure(s->device.Get(), "Scene cut readback failed");
    // detectCut writes exactly 0 or 1 in the first R16G16_FLOAT channel.
    *out = {sizeof(*out), *static_cast<const uint16_t*>(mapped.pData) != 0, cut.previous, cut.current};
    s->immediate->Unmap(cut.staging.Get(), 0);
    s->cutHead = (s->cutHead + 1) % s->cuts.size();
    --s->cutPending;
    return FXRT_OK;
}

int32_t fxSubmitPhasesD3D11(FxRtStream11* s, const FxRtInput11* in,
                            const FxRtPhases* phases, FxRtResult* out) {
    if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult");
    *out = {sizeof(*out)};
    FxRtInput11 batch;
    const float* times;
    if (!s || !fxphase::prepare(in, phases, batch, times))
        return fail(FXRT_INVALID, "Expected zero multiplier/mask and up to five increasing times in (0,1)");
    if (s->model || s->pixelArt) return fail(FXRT_UNSUPPORTED, "Phases require pure flow without pixel art");
    return submitBatch11(s, &batch, out, times);
}

int32_t fxSubmitFlowD3D11(FxRtStream11* s, const FxRtInput11* in, FxRtResult* out) {
    if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult");
    *out = {sizeof(*out)};
    if (!fits(in) || in->multiplier || in->outputMask)
        return fail(FXRT_INVALID, "Flow takes no outputs");
    auto batch = *in;
    batch.multiplier = 2;
    return submitBatch11(s, &batch, out, nullptr, Stage::Estimate);
}

int32_t fxSubmitComposeD3D11(FxRtStream11* s, const FxRtInput11* in,
                             const FxRtPhases* phases, FxRtResult* out) {
    if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult");
    *out = {sizeof(*out)};
    FxRtInput11 batch;
    const float* times;
    if (!s || !fxphase::compose(in, phases, batch, times) || (in->flags & ~FXRT_SKIP_TIMING))
        return fail(FXRT_INVALID, "Expected cached output request");
    if (s->model || s->pixelArt) return fail(FXRT_UNSUPPORTED, "Cached flow requires FLOW without pixel art");
    if (!s->valid || !s->cached) return FXRT_NOT_READY;
    if (in->frameId != s->id) return fail(FXRT_INVALID, "Stale frame ID");
    batch.current = s->previous.Get();
    return submitBatch11(s, &batch, out, times, Stage::Compose);
}

int32_t fxGetRealtimeApiD3D11(uint32_t abi, FxRtApi11* api) {
    if (!fits(api)) return fail(FXRT_INVALID, "Expected full V2 API table");
    *api = {sizeof(*api)};
    if (abi != FXRT_ABI_V2) return fail(FXRT_ABI_MISMATCH, "Unsupported realtime ABI");
    *api = {sizeof(*api), FXRT_ABI_V2, getCaps, create, queryFormat, submit,
        [](FxRtStream11* s) {
            if (!s) return;
            s->valid = s->cached = false;
            s->spare.Reset();
            s->older.Reset();
        },
        [](FxRtStream11* s) { delete s; },
        []() -> const char* { return diagnostic; }, pollTiming};
    return FXRT_OK;
}
