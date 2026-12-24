#include "frayxel_rt_d3d11.h"
#include "d3d11_batch.h"
#include "phase_times.h"
#include <array>
#include <cmath>
#include <cstdio>
#include <memory>
#include <utility>

using Microsoft::WRL::ComPtr;

struct FxRtStream11 {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> immediate;
    std::unique_ptr<FxContext, decltype(&fxDestroy)> gpu{nullptr, fxDestroy};
    std::array<float, 121> weights{};
    bool model = false, pixelArt = false, valid = false, timed = false;
    ComPtr<ID3D11Texture2D> snapshot;
    ComPtr<ID3D11ShaderResourceView> previous;
    DXGI_FORMAT format = DXGI_FORMAT_UNKNOWN;
    UINT width = 0, height = 0;
    uint64_t id = 0, timestamp = 0;

    struct Sample {
        fx11::Queries queries;
        FxRtResult11 batch{};
    };
    std::array<Sample, 8> ring;
    size_t head = 0, pending = 0;
};

namespace {
thread_local char diagnostic[512];

int32_t fail(int32_t status, const char* message) noexcept {
    std::snprintf(diagnostic, sizeof diagnostic, "%s", message);
    return status;
}

int32_t failure(ID3D11Device* device, const char* message) noexcept {
    if (device && FAILED(device->GetDeviceRemovedReason()))
        return fail(FXRT_DEVICE_LOST, "D3D11 device removed; recreate device and stream");
    return fail(FXRT_FAILED, message);
}

template<class T> bool fits(const T* ptr) {
    return ptr && ptr->structSize >= sizeof(T);
}

int32_t getCaps(ID3D11Device* d, FxRtCaps11* caps) {
    if (!fits(caps) || !d) return fail(FXRT_INVALID, "Expected device and FxRtCaps11");
    *caps = {sizeof(*caps), 0, 0, 0};
    if (FAILED(d->GetDeviceRemovedReason())) return failure(d, "Device unavailable");
    if (d->GetFeatureLevel() < D3D_FEATURE_LEVEL_11_0 ||
        (d->GetCreationFlags() & D3D11_CREATE_DEVICE_SINGLETHREADED))
        return fail(FXRT_UNSUPPORTED, "Requires feature level 11.0 and deferred context support");
    caps->flags = FXRT_CAP_FLOW | FXRT_CAP_MODEL_2X | FXRT_CAP_SELECT | FXRT_CAP_SCRGB | FXRT_CAP_HDR10_PQ | FXRT_CAP_PHASES;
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
        (c->options & ~(flowOptions | FXRT_TIMING)))
        return fail(FXRT_INVALID, "Invalid stream config, device or destination");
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
} catch (...) {
    return failure(d, "Stream creation failed");
}

int32_t queryFormat(FxRtStream11* s, uint32_t format, uint32_t* flags) {
    if (flags) *flags = 0;
    if (!s || !flags) return fail(FXRT_INVALID, "Expected stream and format flags");
    return fxQueryFormatD3D11(s->gpu.get(), format, flags) ? failure(s->device.Get(), fxLastError()) : FXRT_OK;
}

int32_t submitBatch11(FxRtStream11* s, const FxRtInput11* in, FxRtResult11* out, const float* times) try {
    if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult11");
    *out = {sizeof(*out), 0, 0, 0};
    if (!s || !fits(in) || !in->current || (in->flags & ~FXRT_RESET_BEFORE) ||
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
    const auto previousId = warm ? 0 : s->id;
    if (in->outputMask) {
        auto& sample = s->ring[(s->head + s->pending) % s->ring.size()];
        auto* timing = s->timed && !warm && s->pending < s->ring.size() ? &sample.queries : nullptr;
        // On warmup validate both bindings against the new image, without dispatch.
        int rc = fx11::submitBatch(s->gpu.get(), warm ? in->current : s->previous.Get(), in->current,
            s->model ? s->weights.data() : nullptr, in->multiplier, in->outputs,
            in->multiplier - 1, true, warm, timing, times);
        if (rc == fx11::invalidBatch) return fail(FXRT_INVALID, fxLastError());
        if (rc) {
            s->valid = false;
            return failure(d, fxLastError());
        }
        if (timing) {
            sample.batch = {sizeof(FxRtResult11), in->outputMask, previousId, in->frameId};
            ++s->pending;
        }
    }
    if (resize) {
        D3D11_TEXTURE2D_DESC history{};
        history.Width = desc.Width;
        history.Height = desc.Height;
        history.MipLevels = history.ArraySize = history.SampleDesc.Count = 1;
        history.Format = view.Format;
        history.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        ComPtr<ID3D11Texture2D> next;
        ComPtr<ID3D11ShaderResourceView> srv;
        if (FAILED(d->CreateTexture2D(&history, nullptr, &next)) ||
            FAILED(d->CreateShaderResourceView(next.Get(), nullptr, &srv))) {
            s->valid = false;
            return failure(d, "History texture allocation failed");
        }
        s->snapshot = std::move(next);
        s->previous = std::move(srv);
        s->format = view.Format;
        s->width = desc.Width;
        s->height = desc.Height;
    }
    // Ordered after ExecuteCommandList on the same immediate context. This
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
    return warm ? FXRT_WARMUP : in->outputMask ? FXRT_OK : FXRT_HISTORY_ONLY;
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
        *out = {sizeof(*out), r.validMask, r.previousId, r.currentId, double(b-a)*ms, double(c-b)*ms};
        return FXRT_OK;
    }
    return FXRT_NOT_READY;
}
} // namespace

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

int32_t fxGetRealtimeApiD3D11(uint32_t abi, FxRtApi11* api) {
    if (!fits(api)) return fail(FXRT_INVALID, "Expected full V2 API table");
    *api = {sizeof(*api)};
    if (abi != FXRT_ABI_V2) return fail(FXRT_ABI_MISMATCH, "Unsupported realtime ABI");
    *api = {sizeof(*api), FXRT_ABI_V2, getCaps, create, queryFormat, submit,
        [](FxRtStream11* s) { if (s) s->valid = false; },
        [](FxRtStream11* s) { delete s; },
        []() -> const char* { return diagnostic; }, pollTiming};
    return FXRT_OK;
}
