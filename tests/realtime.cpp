#include "texture_host.h"
#include "frayxel_rt_d3d11.h"
#include <array>
#include <cmath>
#include "hdr_row.h"
#include "hdr_motion.h"
#include "hud_strokes.h"
#include "phase_cases.h"
#include <limits>

namespace {
FxRtApi11 api{sizeof(api)};
void require(bool ok, const char* why) {
    if (!ok) throw std::runtime_error(why);
}
void expect(int got, int expected) {
    if (got != expected)
        throw std::runtime_error("Expected " + std::to_string(expected) + ", got " +
            std::to_string(got) + ": " + api.lastError());
}
using Stream = std::unique_ptr<FxRtStream11, void (*)(FxRtStream11*)>;
Stream open(Host& host, FxRtConfig11 config) {
    FxRtStream11* stream = nullptr;
    expect(api.create(host.device.Get(), &config, &stream), FXRT_OK);
    return Stream(stream, api.destroy);
}

void compatibility(UINT adapter, UINT deviceFlags) {
    Host host(FX_SHADER_STANDARD, adapter, deviceFlags);
    FxRtCaps caps{sizeof(caps)};
    expect(api.getCaps(host.device.Get(), &caps), FXRT_OK);
    constexpr UINT required = FXRT_CAP_PREPARE | FXRT_CAP_SKIP_TIMING | FXRT_CAP_SCENE_CUT | FXRT_CAP_BALANCED;
    require((caps.flags & required) == required, "Missing compatibility capabilities");
    require(!(caps.flags & FXRT_CAP_BGRA_OUTPUT), "D3D11 advertised Vulkan BGRA output");
    FxRtConfig c{sizeof(c)};
    FxRtStream11* unsupported = nullptr;
    c.options = FXRT_BGRA_OUTPUT;
    expect(api.create(host.device.Get(), &c, &unsupported), FXRT_UNSUPPORTED);
    require(!unsupported, "Unexpected D3D11 stream on failure");
    c.options = 0x80000000u;
    expect(api.create(host.device.Get(), &c, &unsupported), FXRT_INVALID);
    c.options = FXRT_TIMING;
    auto stream = open(host, c);
    auto* s = stream.get();
    constexpr auto fmt = DXGI_FORMAT_R8G8B8A8_UNORM;
    expect(fxPrepareD3D11(s, 0, 64, fmt), FXRT_INVALID);
    expect(fxPrepareD3D11(s, 64, 64, DXGI_FORMAT_UNKNOWN), FXRT_UNSUPPORTED);
    expect(fxPrepareD3D11(s, 64, 64, fmt), FXRT_OK);
    Pair pair(host, 64, 64);
    Pixels white(64*64*4, 255);
    pair.upload(Pixels(white.size(), 0), white);
    FxRtInput11 in{sizeof(in)};
    in.flags = FXRT_READ_SCENE_CUT | FXRT_SKIP_TIMING;
    in.current = pair.a.Get();
    in.multiplier = 2;
    in.outputMask = 1;
    in.outputs[0] = pair.output.Get();
    FxRtResult out{sizeof(out)};
    FxRtSceneCut11 cut{sizeof(cut)};
    in.frameId = 8;
    expect(api.submit(s, &in, &out), FXRT_WARMUP);
    expect(fxPollSceneCutD3D11(s, &cut), FXRT_NOT_READY);
    expect(fxPrepareD3D11(s, 128, 72, fmt), FXRT_OK);
    in.frameId = 9;
    in.current = pair.b.Get();
    host.ctx->CSSetShaderResources(0, 1, pair.a.GetAddressOf());
    host.ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_LINELIST);
    ComPtr<ID3D11Query> clock;
    D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
    check(host.device->CreateQuery(&q, &clock));
    host.ctx->Begin(clock.Get());
    expect(api.submit(s, &in, &out), FXRT_OK);
    host.ctx->End(clock.Get());
    require(out.previousId == 8, "prepare changed history");
    ComPtr<ID3D11ShaderResourceView> saved;
    host.ctx->CSGetShaderResources(0, 1, &saved);
    D3D11_PRIMITIVE_TOPOLOGY topology{};
    host.ctx->IAGetPrimitiveTopology(&topology);
    require(saved.Get() == pair.a.Get() && topology == D3D11_PRIMITIVE_TOPOLOGY_LINELIST, "host state lost");
    in.frameId = 10;
    expect(api.submit(s, &in, &out), FXRT_OK);
    pair.compare(white); // blocking readback only in the test
    expect(fxPollSceneCutD3D11(s, &cut), FXRT_OK);
    require(cut.sceneCut && cut.previousId == 8 && cut.currentId == 9, "missing cut");
    expect(fxPollSceneCutD3D11(s, &cut), FXRT_OK);
    require(!cut.sceneCut && cut.currentId == 10, "spurious cut");
    expect(fxPollSceneCutD3D11(s, &cut), FXRT_NOT_READY);
    FxRtTiming t{sizeof(t)};
    expect(api.pollTiming(s, &t), FXRT_NOT_READY);
}

void sequence(Host& host, bool performance) {
    FxRtConfig11 config{sizeof(config)};
    config.shaderVariant = performance ? FXRT_PERFORMANCE : FXRT_STANDARD;
    config.options = FXRT_TIMING | FXRT_HALF_FLOW;
    config.lumaMode = FX_LUMA_MIXED;
    auto s = open(host, config);
    unsigned flags = 0;
    expect(api.queryFormat(s.get(), DXGI_FORMAT_B8G8R8A8_UNORM, &flags), FXRT_OK);
    require(flags == FX_SDR_INPUT, "BGRA input");
    FxRtTiming11 t{sizeof(t)};
    expect(api.pollTiming(s.get(), &t), FXRT_NOT_READY);
    require(!fxSetLumaMode(host.memory.get(), FX_LUMA_MIXED) &&
            !fxSetHalfFlow(host.memory.get(), 1), "Configure reference");
    uint64_t id = 0;
    for (UINT width : {253u, 255u}) {
        constexpr UINT h = 141;
        Pair input(host, width, h), second(host, width, h), third(host, width, h),
             fourth(host, width, h), fifth(host, width, h);
        Pair* targets[]{&input, &second, &third, &fourth, &fifth};
        Pixels a(width*h*4), b(a.size()), blank(a.size());
        FxRtResult11 result{sizeof(result)};
        FxRtInput11 in{sizeof(in)};
        in.current = input.b.Get();
        auto step = [&](UINT n, UINT mask, int status, UINT reset = 0) {
            in.flags = reset;
            in.frameId = ++id;
            in.timestampNs = id * 100;
            in.multiplier = n;
            in.outputMask = mask;
            for (size_t k = 0; k < b.size(); ++k) b[k] = uint8_t(k * 7 + k / 31 + id * 23);
            // Same host texture every time; a retained SRV alone would read B twice.
            host.ctx->UpdateSubresource(input.right.Get(), 0, nullptr, b.data(), width*4, 0);
            const float clear[4]{};
            for (UINT i = 0; i < FX_MAX_OUTPUTS; ++i) {
                auto* uav = targets[i]->output.Get();
                host.ctx->ClearUnorderedAccessViewFloat(uav, clear);
                in.outputs[i] = (mask & (1u<<i)) ? uav : nullptr;
            }
            expect(api.submit(s.get(), &in, &result), status);
            require(result.currentId == id && result.previousId == (status == FXRT_WARMUP ? 0 : id-1)
                && result.validMask == (status == FXRT_OK ? mask : 0), "Frame identity or mask");
            Pixels ref((n-1)*b.size());
            if (status == FXRT_OK && fxInterpolate(host.memory.get(), width, h, a.data(), b.data(), n,
                                                   ref.data(), ref.size(), nullptr))
                throw std::runtime_error(fxLastError());
            for (UINT i = 0; i < FX_MAX_OUTPUTS; ++i) {
                if (result.validMask & (1u<<i)) {
                    auto start = ref.begin() + i*b.size();
                    targets[i]->compare(Pixels(start, start+b.size()));
                } else targets[i]->compare(blank);
            }
            a.swap(b);
        };
        // An abrupt dark/light cut must choose endpoints even when only the
        // final phase is requested. Reuse the same input resource throughout.
        for (auto mask : {0u, 7u, 4u, 3u}) {
            in.frameId = ++id;
            in.flags = mask ? 0 : FXRT_RESET_BEFORE;
            in.multiplier = 4;
            in.outputMask = mask;
            for (size_t k = 0; k < b.size(); ++k)
                b[k] = k % 4 == 3 ? 255 : uint8_t((k + id) % 32 + (id % 2 ? 0 : 200));
            host.ctx->UpdateSubresource(input.right.Get(), 0, nullptr, b.data(), width*4, 0);
            for (UINT i = 0; i < FX_MAX_OUTPUTS; ++i)
                in.outputs[i] = mask & (1u << i) ? targets[i]->output.Get() : nullptr;
            expect(api.submit(s.get(), &in, &result), mask ? FXRT_OK : FXRT_WARMUP);
            require(result.validMask == mask, "Scene cut changed output mask");
            for (UINT i = 0; i < FX_MAX_OUTPUTS; ++i)
                if (mask & (1u << i)) targets[i]->compare(i == 2 ? b : a);
            a.swap(b);
        }
        api.reset(s.get());
        step(2, 1, FXRT_WARMUP);
        step(2, 1, FXRT_OK);
        step(4, 7, FXRT_OK);
        auto bad = in;
        bad.outputs[1] = bad.outputs[0];
        bad.flags = FXRT_RESET_BEFORE;
        expect(api.submit(s.get(), &bad, &result), FXRT_INVALID);
        require(result.validMask == 0, "Rejected output was marked valid");
        bad = in;
        bad.current = input.alias.Get();
        expect(api.submit(s.get(), &bad, &result), FXRT_INVALID);
        bad = in;
        bad.outputMask = 8;
        expect(api.submit(s.get(), &bad, &result), FXRT_INVALID);
        step(4, 6, FXRT_OK);
        step(2, 0, FXRT_HISTORY_ONLY);
        step(3, 3, FXRT_OK);
        step(3, 1, FXRT_OK);
        step(3, 2, FXRT_OK);
        for (UINT n : {5u, 6u})
            for (UINT mask = 1; mask < (1u << (n-1)); ++mask)
                step(n, mask, FXRT_OK);
        bad = in;
        bad.outputs[4] = bad.outputs[0];
        expect(api.submit(s.get(), &bad, &result), FXRT_INVALID);
        bad = in;
        bad.structSize -= 2 * sizeof(bad.outputs[0]);
        expect(api.submit(s.get(), &bad, &result), FXRT_INVALID);
        step(2, 1, FXRT_WARMUP, FXRT_RESET_BEFORE);
        api.reset(s.get());
        step(2, 0, FXRT_WARMUP);
        step(2, 1, FXRT_OK);
        in.timestampNs = 1;
        expect(api.submit(s.get(), &in, &result), FXRT_WARMUP);
        require(!result.validMask, "Timestamp discontinuity");
    }
    // The comparisons above drained the GPU. The full query ring must not
    // block or overwrite early samples, even when the user stops polling.
    unsigned samples = 0;
    uint64_t last = 0;
    int rc;
    while ((rc = api.pollTiming(s.get(), &t)) == FXRT_OK) {
        require(t.currentId > last && t.previousId+1 == t.currentId && t.validMask &&
                t.flowMs >= 0 && t.fusionMs >= 0, "Invalid GPU sample");
        last = t.currentId;
        ++samples;
    }
    expect(rc, FXRT_NOT_READY);
    require(samples > 0 && samples <= 8, "No GPU measurements after readback");
    std::cout << "GPU samples: " << samples << '\n';
}

void resizeAndOptions(Host& host) {
    FxRtConfig11 config{sizeof(config)};
    config.options = FXRT_PIXEL_ART | FXRT_WIDE_MOTION;
    auto stream = open(host, config);
    unsigned flags = 0;
    expect(api.queryFormat(stream.get(), DXGI_FORMAT_R10G10B10A2_UNORM, &flags), FXRT_OK);
    uint64_t id = 0;
    for (UINT h : {720u, 1080u, 1440u, 720u}) {
        const bool ten = h == 1080 && flags == (FX_SDR_INPUT | FX_SDR_OUTPUT);
        Pair pair(host, h*16/9, h, false, ten ? DXGI_FORMAT_R10G10B10A2_UNORM : DXGI_FORMAT_R8G8B8A8_UNORM);
        Pixels pixels(size_t(pair.w)*h*4, 255);
        pair.upload(pixels, pixels);
        FxRtInput11 in{sizeof(in), 0, 2, 1, ++id, 0, pair.a.Get(), {pair.output.Get()}};
        FxRtResult11 result{sizeof(result)};
        expect(api.submit(stream.get(), &in, &result), FXRT_WARMUP);
        in.frameId = ++id;
        in.current = pair.b.Get();
        expect(api.submit(stream.get(), &in, &result), FXRT_OK);
        pair.compare(pixels);
    }
}

void performanceSizes(Host& host) {
    FxRtConfig11 config{sizeof(config)};
    config.shaderVariant = FXRT_PERFORMANCE;
    config.options = FXRT_HALF_FLOW;
    auto stream = open(host, config);
    UINT id = 0;
    // Half flow starts at 40. Two active search levels start at 79.
    for (UINT h : {39u, 40u, 78u, 79u, 80u, 159u, 78u}) {
        Pair p(host, 321, h);
        Pixels pixels(p.w*h*4, 255);
        p.upload(pixels, pixels);
        FxRtInput11 in{sizeof(in), 0, 2, 1, ++id, 0, p.a.Get(), {p.output.Get()}};
        FxRtResult11 result{sizeof(result)};
        expect(api.submit(stream.get(), &in, &result), FXRT_WARMUP);
        in.current = p.b.Get();
        in.frameId = ++id;
        expect(api.submit(stream.get(), &in, &result), FXRT_OK);
        p.compare(pixels);
    }
}

void fixedStrokes(Host& host, UINT variant) {
    FxRtConfig11 c{sizeof(c)};
    c.shaderVariant = variant;
    auto s = open(host, c);
    Pair p(host, hud::width, hud::height);
    auto image = [](UINT id) {
        Pixels data(hud::width * hud::height * 4);
        uint32_t line[hud::width];
        for (UINT y = 0; y < hud::height; ++y) {
            hud::row(line, hud::width, y, id, 4, false);
            std::memcpy(data.data() + y * sizeof(line), line, sizeof(line));
        }
        return data;
    };
    p.upload(image(1), image(2));
    FxRtInput11 in{sizeof(in), 0, 2, 1, 1, 0, p.a.Get()};
    in.outputs[0] = p.output.Get();
    FxRtResult r{sizeof(r)};
    expect(api.submit(s.get(), &in, &r), FXRT_WARMUP);
    in.frameId = 2;
    in.current = p.b.Get();
    expect(api.submit(s.get(), &in, &r), FXRT_OK);
    host.ctx->CopyResource(p.staging.Get(), p.target.Get());
    D3D11_MAPPED_SUBRESOURCE data{};
    check(host.ctx->Map(p.staging.Get(), 0, D3D11_MAP_READ, 0, &data));
    bool ok = hud::preserved(data.pData, data.RowPitch);
    host.ctx->Unmap(p.staging.Get(), 0);
    require(ok, "fixed HUD strokes lost");
}

#ifdef FX_LINE_FLOW
// Vary spacing and contrast so the correct 7.5 px displacement can be
// distinguished from a near-stationary match to the neighboring rail.
void movingRails(Host& host, UINT variant) {
    constexpr UINT w = 640, h = 360;
    auto frame = [=](double shift) {
        Pixels pixels(w*h*4, 255);
        for (UINT y = 0; y < h; ++y) {
            for (UINT x = 0; x < w; ++x) {
                const double u = x + .012*y - shift;
                const double k = std::round(u/8);
                const double d = std::abs(u - 8*k - .88*std::sin(1.78*k));
                const double alpha = std::clamp(1.46-d, 0., 1.);
                const double color = 155 + 50*std::cos(2.3*k) + 15*std::sin(.03*y);
                auto* rgb = pixels.data() + (y*w+x)*4;
                rgb[0] = rgb[1] = rgb[2] = uint8_t(38 + alpha*(color-38));
            }
        }
        return pixels;
    };
    FxRtConfig c{sizeof(c)};
    c.shaderVariant = variant;
    auto s = open(host, c);
    Pair p(host, w, h);
    p.upload(frame(-3.75), frame(3.75));
    const auto truth = frame(0);
    FxRtResult result{sizeof(result)};
    FxRtInput11 in{sizeof(in), 0, 2, 0, 1, 0, p.a.Get()};
    expect(api.submit(s.get(), &in, &result), FXRT_WARMUP);
    in = {sizeof(in), 0, 2, 1, 2, 0, p.b.Get(), {p.output.Get()}};
    expect(api.submit(s.get(), &in, &result), FXRT_OK);
    host.ctx->CopyResource(p.staging.Get(), p.target.Get());
    D3D11_MAPPED_SUBRESOURCE data{};
    check(host.ctx->Map(p.staging.Get(), 0, D3D11_MAP_READ, 0, &data));
    UINT error = 0;
    for (UINT y = 0; y < h; ++y) {
        auto* row = static_cast<const uint8_t*>(data.pData) + data.RowPitch*y;
        for (UINT x = 0; x < w; ++x)
            error += std::abs(int(row[4*x]) - truth[4*(y*w+x)]);
    }
    host.ctx->Unmap(p.staging.Get(), 0);
    // Measured MAE ~5.4 with correction and ~12.3 without on both adapters.
    require(error < 9*w*h, "Repeated rail motion lost");
}
#endif

void cached(Host& host, UINT variant, UINT w, UINT h, UINT color = 0) {
    FxRtConfig c{sizeof(c)};
    c.shaderVariant = variant;
    c.options = color | (variant == FXRT_PERFORMANCE ? FXRT_HALF_FLOW : 0);
    auto reference = open(host, c);
    c.options |= FXRT_TIMING;
    auto stream = open(host, c);
    auto* s = stream.get();
    const bool fp16 = color == FXRT_SCRGB;
    const auto fmt = fp16 ? DXGI_FORMAT_R16G16B16A16_FLOAT :
                     color ? DXGI_FORMAT_R10G10B10A2_UNORM : DXGI_FORMAT_R8G8B8A8_UNORM;
    Pair src(host, w, h, false, fmt), dst(host, w, h, false, fmt);
    const UINT pitch = w * src.bpp;
    Pixels a(pitch*h), b(a.size()), blank(a.size());
    if (color) {
        std::vector<UINT> row(pitch / 4);
        for (UINT y = 0; y < h; ++y) {
            hdrMotion::row(row.data(), w, y, 1, src.bpp, fp16);
            std::memcpy(a.data() + y*pitch, row.data(), pitch);
            hdrMotion::row(row.data(), w, y, 2, src.bpp, fp16);
            std::memcpy(b.data() + y*pitch, row.data(), pitch);
        }
    } else for (UINT i = 0; i < a.size(); ++i) {
        a[i] = uint8_t(i * 7 + i / 31);
        b[i] = uint8_t((i+12) * 7 + (i+12) / 31);
    }
    src.upload(a, b);
    FxRtResult result{sizeof(result)};
    FxRtInput11 in{sizeof(in), 0, 0, 0, 1, 100, src.a.Get()};
    expect(fxSubmitFlowD3D11(s, &in, &result), FXRT_WARMUP);
    in = {sizeof(in), 0, 0, 0, 2, 200, src.b.Get()};
    expect(fxSubmitFlowD3D11(s, &in, &result), FXRT_OK);
    require(!result.validMask && result.previousId == 1 && result.currentId == 2, "flow pair");
    expect(fxPrepareD3D11(s, w+1, h, fmt), FXRT_NOT_READY);
    FxRtTiming t{sizeof(t)};
    auto check = [&](UINT n, UINT index, const FxRtPhases* ph) {
        src.upload(a, b);
        FxRtInput11 req{sizeof(req), FXRT_RESET_BEFORE, 2, 0, 1, 0, src.a.Get()};
        expect(api.submit(reference.get(), &req, &result), FXRT_WARMUP);
        req = {sizeof(req), 0, n, ph ? 0u : 1u << index, 2, 0, src.b.Get()};
        req.outputs[index] = src.output.Get();
        expect(ph ? fxSubmitPhasesD3D11(reference.get(), &req, ph, &result)
                  : api.submit(reference.get(), &req, &result), FXRT_OK);
        src.upload(blank, blank);
        req.current = nullptr;
        req.outputs[index] = dst.output.Get();
        expect(fxSubmitComposeD3D11(s, &req, ph, &result), FXRT_OK);
        require(result.previousId == 1 && result.currentId == 2 && result.validMask == (1u << index),
                "cached result");
        host.ctx->CopyResource(src.staging.Get(), src.target.Get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        ::check(host.ctx->Map(src.staging.Get(), 0, D3D11_MAP_READ, 0, &mapped));
        Pixels expected(a.size());
        bool valid = true;
        for (UINT y = 0; y < h; ++y) {
            auto *row = static_cast<uint8_t*>(mapped.pData) + y*mapped.RowPitch;
            std::memcpy(expected.data() + y*pitch, row, pitch);
            if (color) valid &= hdrMotion::inRange(reinterpret_cast<const UINT*>(row), w, fp16);
        }
        host.ctx->Unmap(src.staging.Get(), 0);
        require(valid, "moving HDR output out of range");
        dst.compare(expected);
        while (api.pollTiming(s, &t) == FXRT_OK)
            require(t.validMask ? !t.flowMs && t.fusionMs > 0 : t.flowMs > 0 && !t.fusionMs, "split timing");
    };
    for (UINT n = 2; n <= 6; ++n)
        for (UINT i = 0; i < n-1; ++i) check(n, i, nullptr);
    for (UINT i : {3u, 0u, 4u, 2u, 1u}) {
        FxRtPhases ph{1, {phaseCases[4].times[i]}};
        check(0, 0, &ph);
    }
    in = {sizeof(in), 0, 2, 1, 3, 0, nullptr, {dst.output.Get()}};
    expect(fxSubmitComposeD3D11(s, &in, nullptr, &result), FXRT_INVALID);
    in.frameId = 2;
    api.reset(s);
    expect(fxSubmitComposeD3D11(s, &in, nullptr, &result), FXRT_NOT_READY);
}

void cachedSizes(Host& host, UINT variant) {
    // Cover both the short pyramid without a search parent and a fourth
    // level with partial 4x4 cells. Reuse the cached grid across all phases.
    cached(host, variant, 253, 141);
    cached(host, variant, 509, 281);
    for (auto color : {FXRT_SCRGB, FXRT_HDR10_PQ})
        cached(host, variant, hdrMotion::width, hdrMotion::height, color);
}

void phases(Host& host, UINT variant) {
    FxRtConfig11 c{sizeof(c)};
    c.shaderVariant = variant;
    c.options = variant == FXRT_PERFORMANCE ? FXRT_HALF_FLOW : 0;
    auto s = open(host, c);
    constexpr UINT w = 129, h = 73;
    Pair src(host, w, h);
    std::array<std::unique_ptr<Pair>, FX_MAX_OUTPUTS> dst;
    for (auto& p : dst) p = std::make_unique<Pair>(host, w, h);
    FxRtInput11 in{sizeof(in)};
    FxRtResult result{sizeof(result)};
    FxRtPhases empty{};
    auto warm = [&] {
        in = {sizeof(in), FXRT_RESET_BEFORE, 0, 0, 1, 0, src.a.Get()};
        expect(fxSubmitPhasesD3D11(s.get(), &in, &empty, &result), FXRT_WARMUP);
        in = {sizeof(in), 0, 0, 0, 2, 0, src.b.Get()};
    };
    auto gray = [=](uint8_t value) {
        Pixels data(w*h*4, value);
        for (size_t i = 3; i < data.size(); i += 4) data[i] = 255;
        return data;
    };
    src.upload(gray(0), gray(255));
    warm();
    expect(fxSubmitPhasesD3D11(s.get(), &in, &empty, &result), FXRT_HISTORY_ONLY);
    for (const auto& ph : phaseCases) {
        warm();
        for (UINT i = 0; i < ph.count; ++i) in.outputs[i] = dst[i]->output.Get();
        for (const auto& bad : invalidCases)
            expect(fxSubmitPhasesD3D11(s.get(), &in, &bad, &result), FXRT_INVALID);
        expect(fxSubmitPhasesD3D11(s.get(), &in, nullptr, &result), FXRT_INVALID);
        expect(fxSubmitPhasesD3D11(s.get(), &in, &ph, &result), FXRT_OK);
        require(result.previousId == 1 && result.validMask == (1u << ph.count)-1, "phase batch");
        for (UINT i = 0; i < ph.count; ++i) dst[i]->compare(gray(ph.times[i] <= 0.5f ? 0 : 255));
    }
    // Even a non-cut flat patch used to borrow several codes from the far frame.
    src.upload(gray(100), gray(125));
    warm();
    FxRtPhases edges{2, {0.000001f, 0.999999f}};
    in.outputs[0] = dst[0]->output.Get();
    in.outputs[1] = dst[1]->output.Get();
    in.multiplier = 3;
    expect(fxSubmitPhasesD3D11(s.get(), &in, &edges, &result), FXRT_INVALID);
    in.multiplier = 0;
    expect(fxSubmitPhasesD3D11(s.get(), &in, &edges, &result), FXRT_OK);
    dst[0]->compare(gray(100));
    dst[1]->compare(gray(125));
    // Stable bright patch: HUD protection returns the known time-weighted color.
    src.upload(gray(243), gray(251));
    // Choose integral code values to avoid GPU-specific UNORM tie rounding.
    FxRtPhases ph{5, {0.125f, 0.25f, 0.375f, 0.625f, 0.875f}};
    for (ph.count = 1; ph.count <= FX_MAX_OUTPUTS; ++ph.count) {
        warm();
        for (UINT i = 0; i < ph.count; ++i) in.outputs[i] = dst[i]->output.Get();
        expect(fxSubmitPhasesD3D11(s.get(), &in, &ph, &result), FXRT_OK);
        for (UINT i = 0; i < ph.count; ++i)
            dst[i]->compare(gray(uint8_t(243 + 8*ph.times[i])), nullptr, 2, result.validMask, i);
    }
}

void hdr(Host& host, UINT variant) {
    FxRtConfig11 c{sizeof(c)};
    c.options = FXRT_SCRGB | FXRT_HDR10_PQ;
    FxRtStream11* raw = nullptr;
    expect(api.create(host.device.Get(), &c, &raw), FXRT_INVALID);
    for (bool fp16 : {false, true}) {
        c.shaderVariant = variant;
        c.options = (fp16 ? FXRT_SCRGB : FXRT_HDR10_PQ) | (variant == FXRT_PERFORMANCE ? FXRT_HALF_FLOW : 0);
        auto s = open(host, c);
        auto fmt = fp16 ? DXGI_FORMAT_R16G16B16A16_FLOAT : DXGI_FORMAT_R10G10B10A2_UNORM;
        unsigned flags;
        expect(api.queryFormat(s.get(), DXGI_FORMAT_R8G8B8A8_UNORM, &flags), FXRT_OK);
        require(!flags, "HDR mismatch");
        expect(api.queryFormat(s.get(), fmt, &flags), FXRT_OK);
        require(flags == (FX_FORMAT_INPUT | FX_FORMAT_OUTPUT), "HDR format");
        Pair p(host, 129, 73, false, fmt);
        auto pixels = [&](UINT id) {
            std::vector<UINT> data(p.w*p.h*p.bpp/4);
            hdrRow(data.data(), p.w*p.h, 0, id, p.bpp, fp16);
            auto bytes = reinterpret_cast<const uint8_t*>(data.data());
            return Pixels(bytes, bytes + data.size()*4);
        };
        p.upload(pixels(1), pixels(2));
        FxRtInput11 in{sizeof(in), 0, 6, 4, 1, 0, p.a.Get(), {nullptr, nullptr, p.output.Get()}};
        FxRtResult11 result{sizeof(result)};
        expect(api.submit(s.get(), &in, &result), FXRT_WARMUP);
        in.frameId = 2;
        in.current = p.b.Get();
        expect(api.submit(s.get(), &in, &result), FXRT_OK);
        p.compare(pixels(3));
        Pair second(host, 129, 73, false, fmt);
        in = {sizeof(in), FXRT_RESET_BEFORE, 0, 0, 3, 0, p.a.Get(), {p.output.Get(), second.output.Get()}};
        FxRtPhases times{2, {0.5f, 0.73f}};
        expect(fxSubmitPhasesD3D11(s.get(), &in, &times, &result), FXRT_WARMUP);
        in.flags = 0;
        in.frameId = 4;
        in.current = p.b.Get();
        expect(fxSubmitPhasesD3D11(s.get(), &in, &times, &result), FXRT_OK);
        p.compare(pixels(3));
        in = {sizeof(in), FXRT_RESET_BEFORE, 0, 0, 5, 0, p.a.Get()};
        expect(fxSubmitFlowD3D11(s.get(), &in, &result), FXRT_WARMUP);
        in = {sizeof(in), 0, 0, 0, 6, 0, p.b.Get()};
        expect(fxSubmitFlowD3D11(s.get(), &in, &result), FXRT_OK);
        in.current = nullptr;
        in.outputs[0] = second.output.Get();
        in.outputs[1] = p.output.Get();
        expect(fxSubmitComposeD3D11(s.get(), &in, &times, &result), FXRT_OK);
        second.compare(pixels(3));
    }
}

void modelAndFormat(Host& host) {
    FxRtConfig11 c{sizeof(c), FXRT_MODEL_2X};
    FxRtStream11* raw = nullptr;
    expect(api.create(host.device.Get(), &c, &raw), FXRT_INVALID);
    std::array<float,121> weights{};
    c.weights = weights.data();
    c.weightCount = 121;
    weights[0] = std::numeric_limits<float>::infinity();
    expect(api.create(host.device.Get(), &c, &raw), FXRT_INVALID);
    weights[0] = weights[108] = weights[120] = 1;
    auto s = open(host, c);
    auto saved = weights;
    weights.fill(std::numeric_limits<float>::quiet_NaN());
    Pair bgra(host, 64, 64, true);
    Pixels a(64*64*4), b(a.size()), ref(a.size());
    for (size_t k=0; k<a.size(); ++k) { a[k] = uint8_t(k*7); b[k] = uint8_t(k/13); }
    auto upload = [&](Pixels data) {
        for (size_t i=0; i<data.size(); i+=4) std::swap(data[i], data[i+2]);
        host.ctx->UpdateSubresource(bgra.right.Get(), 0, nullptr, data.data(), 64*4, 0);
    };
    FxRtInput11 in{sizeof(in), 0, 2, 1, 1, 0, bgra.b.Get(), {bgra.output.Get()}};
    FxRtResult11 result{sizeof(result)};
    upload(a);
    expect(api.submit(s.get(), &in, &result), FXRT_WARMUP);
    upload(b);
    in.frameId++;
    expect(api.submit(s.get(), &in, &result), FXRT_OK);
    require(!fxMidpoint(host.memory.get(), 64, 64, a.data(), b.data(), saved.data(), ref.data(), nullptr),
            "Model reference");
    bgra.compare(ref);
    in.multiplier = 3;
    expect(api.submit(s.get(), &in, &result), FXRT_INVALID);
    in.multiplier = 2;
    in.current = bgra.a.Get();
    host.ctx->UpdateSubresource(bgra.left.Get(), 0, nullptr, a.data(), 64*4, 0);
    expect(api.submit(s.get(), &in, &result), FXRT_WARMUP);
    FxRtTiming11 timing{sizeof(timing)};
    expect(api.pollTiming(s.get(), &timing), FXRT_UNSUPPORTED);
}
}

int main(int argc, char** argv) try {
    require(fxGetRealtimeApiD3D11(0x00010000u, &api) == FXRT_ABI_MISMATCH && !api.submit, "Wrong ABI");
    api.structSize = 4;
    require(fxGetRealtimeApiD3D11(FXRT_ABI_V2, &api) == FXRT_INVALID, "Short API");
    api.structSize = sizeof(api);
    require(fxGetRealtimeApiD3D11(FXRT_ABI_V2, &api) == FXRT_OK && api.abiVersion == FXRT_ABI_V2,
            "API unavailable");
    for (UINT flags : {0u, UINT(D3D11_CREATE_DEVICE_SINGLETHREADED)})
        compatibility(argc > 1 ? std::stoul(argv[1]) : 0, flags);
    for (bool performance : {false, true}) {
        Host host(performance ? FX_SHADER_PERFORMANCE : FX_SHADER_STANDARD, argc > 1 ? std::stoul(argv[1]) : 0);
        FxRtCaps11 caps{sizeof(caps)};
        expect(api.getCaps(host.device.Get(), &caps), FXRT_OK);
        require(caps.maxFlowMultiplier == 6 && caps.maxModelMultiplier == 2, "Caps");
        require((caps.flags & FXRT_CAP_SCRGB) && (caps.flags & FXRT_CAP_HDR10_PQ), "HDR caps");
        require(caps.flags & FXRT_CAP_PHASES, "phase capability");
        const auto variant = performance ? FXRT_PERFORMANCE : FXRT_STANDARD;
        require(caps.flags & FXRT_CAP_CACHED_FLOW, "cached flow capability");
        cachedSizes(host, variant);
        phases(host, variant);
        hdr(host, variant);
        if (!performance) {
            FxRtConfig11 bad{sizeof(bad)};
            bad.shaderVariant = FXRT_BALANCED;
            FxRtStream11* unused = nullptr;
            for (auto option : {FXRT_HALF_FLOW, FXRT_PIXEL_ART}) {
                bad.options = option;
                expect(api.create(host.device.Get(), &bad, &unused), FXRT_UNSUPPORTED);
            }
            bad.options = 0;
            bad.lumaMode = FX_LUMA_MIXED;
            expect(api.create(host.device.Get(), &bad, &unused), FXRT_UNSUPPORTED);
            cachedSizes(host, FXRT_BALANCED);
            phases(host, FXRT_BALANCED);
            fixedStrokes(host, FXRT_STANDARD);
            fixedStrokes(host, FXRT_BALANCED);
#ifdef FX_LINE_FLOW
            movingRails(host, FXRT_STANDARD);
            movingRails(host, FXRT_BALANCED);
#endif
            hdr(host, FXRT_BALANCED);
        }
        modelAndFormat(host);
        if (performance) performanceSizes(host);
        else resizeAndOptions(host);
        sequence(host, performance);
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
