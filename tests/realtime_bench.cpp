// Offline D3D11 stage timings for a fixed pair of GPU-resident RGBA8 images.
#include "texture_host.h"
#include "frayxel_rt_d3d11.h"
#include "phase_cases.h"
#include <chrono>
#include <fstream>
#include <random>

int wmain(int argc, wchar_t** argv) try {
    bool phases = argc == 7 && std::wstring(argv[6]) == L"--phases";
    bool profiles = argc == 7 && std::wstring(argv[6]) == L"--profiles";
    bool dump = argc >= 8 && argc <= 7+FX_MAX_OUTPUTS && std::wstring(argv[5]) == L"--dump";
    if (argc != 6 && !phases && !profiles && !dump)
        throw std::invalid_argument("Usage: frayxel_rt_bench adapter width height pair.rgba rounds [--phases|--profiles]");
    const UINT adapter = std::stoul(argv[1]), w = std::stoul(argv[2]), h = std::stoul(argv[3]);
    const int rounds = dump ? 1 : std::stoi(argv[5]);
    if (std::min(w,h) < 32 || std::max(w,h) > 16384 || rounds < 1)
        throw std::invalid_argument("Invalid dimensions or iteration count");
    std::ifstream file(argv[4], std::ios::binary | std::ios::ate);
    const size_t bytes = size_t(w) * h * 4;
    if (!file || file.tellg() != std::streamoff(2 * bytes))
        throw std::invalid_argument("Expected exactly two tightly packed RGBA8 images");
    Pixels a(bytes), b(bytes);
    if (!file.seekg(0).read(reinterpret_cast<char*>(a.data()), bytes)
                      .read(reinterpret_cast<char*>(b.data()), bytes))
        throw std::runtime_error("Failed to read input");

    Host host(FX_SHADER_STANDARD, adapter);
    std::wcerr << fxAdapter(host.direct.get()) << L'\n';
    Pair pair(host, w, h);
    pair.upload(a, b);
    ComPtr<ID3D11UnorderedAccessView> outputs[FX_MAX_OUTPUTS]{pair.output};
    D3D11_TEXTURE2D_DESC desc{};
    pair.target->GetDesc(&desc);
    for (int i = 1; i < FX_MAX_OUTPUTS; ++i) {
        ComPtr<ID3D11Texture2D> image;
        check(host.device->CreateTexture2D(&desc, nullptr, &image));
        check(host.device->CreateUnorderedAccessView(image.Get(), nullptr, &outputs[i]));
    }
    FxRtApi11 api{sizeof(api)};
    if (fxGetRealtimeApiD3D11(FXRT_ABI_V2, &api) != FXRT_OK)
        throw std::runtime_error("Missing realtime V2 API");
    auto expect = [&](int status, int wanted) {
        if (status != wanted)
            throw std::runtime_error("Unexpected status " + std::to_string(status) + ": " + api.lastError());
    };
    using Stream = std::unique_ptr<FxRtStream11, decltype(api.destroy)>;
    // Readback is separate from the timed runs. Use --dump out.rgba t1 [t2 ...].
    if (dump) {
        FxRtConfig config{sizeof(config)};
        FxRtStream11* raw = nullptr;
        expect(api.create(host.device.Get(), &config, &raw), FXRT_OK);
        Stream stream(raw, api.destroy);
        FxRtInput11 in{sizeof(in), 0, 0, 0, 1, 0, pair.a.Get()};
        FxRtResult result{sizeof(result)};
        FxRtPhases times{};
        expect(fxSubmitPhasesD3D11(raw, &in, &times, &result), FXRT_WARMUP);
        in.current = pair.b.Get();
        in.frameId = 2;
        times.count = argc - 7;
        for (UINT i = 0; i < times.count; ++i) {
            times.times[i] = std::stof(argv[i+7]);
            in.outputs[i] = outputs[i].Get();
        }
        expect(fxSubmitPhasesD3D11(raw, &in, &times, &result), FXRT_OK);
        std::ofstream fileOut(argv[6], std::ios::binary);
        for (UINT i = 0; i < times.count; ++i) {
            ComPtr<ID3D11Resource> image;
            outputs[i]->GetResource(&image);
            host.ctx->CopyResource(pair.staging.Get(), image.Get());
            D3D11_MAPPED_SUBRESOURCE data{};
            check(host.ctx->Map(pair.staging.Get(), 0, D3D11_MAP_READ, 0, &data));
            for (UINT y = 0; y < h; ++y)
                fileOut.write(static_cast<const char*>(data.pData) + y*data.RowPitch, w*4);
            host.ctx->Unmap(pair.staging.Get(), 0);
        }
        if (!fileOut.flush()) throw std::runtime_error("Writing phase output failed");
        return 0;
    }
    std::vector<Stream> streams;
    struct Case { UINT variant, half, rate; FxRtStream11* stream; uint64_t id; bool custom; };
    std::vector<Case> cases;
    auto add = [&](UINT variant, UINT halfFlow, bool custom) {
        FxRtConfig11 config{sizeof(config)};
        config.shaderVariant = variant;
        config.options = FXRT_TIMING | (halfFlow ? FXRT_HALF_FLOW : 0);
        FxRtStream11* s = nullptr;
        expect(api.create(host.device.Get(), &config, &s), FXRT_OK);
        streams.emplace_back(s, api.destroy);
        for (UINT rate : {2u, 3u, 4u, 5u, 6u}) cases.push_back({variant, halfFlow, rate, s, 0, custom});
    };
    if (profiles) {
        for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE})
            add(variant, variant == FXRT_PERFORMANCE, false);
    } else {
        // Preserve the legacy matrix and the fixed/custom timing rings.
        for (UINT fast : {0u, 1u}) for (UINT half : {0u, 1u})
            add(fast ? FXRT_PERFORMANCE : FXRT_STANDARD, phases ? fast : half, phases && half);
    }

    std::mt19937 random(706);
    uint64_t id = 0;
    if (phases) std::cout << "mode,";
    std::cout << "adapter,width,height,round," << (profiles ? "variant" : "fast")
              << ",half,multiplier,flow_ms,fusion_ms,total_ms\n";
    for (int round = -8; round < rounds; ++round) {
        std::shuffle(cases.begin(), cases.end(), random);
        for (auto& c : cases) {
            // Prime A without generating B->A. Only A->B produces a timing record.
            FxRtInput11 in{sizeof(in)};
            FxRtResult11 out{sizeof(out)};
            in.multiplier = c.rate;
            in.frameId = ++id;
            in.current = pair.a.Get();
            in.flags = FXRT_RESET_BEFORE;
            expect(api.submit(c.stream, &in, &out), FXRT_WARMUP);
            in.flags = 0;
            in.frameId = c.id = ++id;
            in.current = pair.b.Get();
            in.outputMask = (1u << (c.rate - 1)) - 1;
            for (UINT i = 0; i < c.rate - 1; ++i) in.outputs[i] = outputs[i].Get();
            UINT mask = in.outputMask;
            if (c.custom) {
                in.multiplier = in.outputMask = 0;
                expect(fxSubmitPhasesD3D11(c.stream, &in, &phaseCases[c.rate-2], &out), FXRT_OK);
            } else {
                expect(api.submit(c.stream, &in, &out), FXRT_OK);
            }
            if (out.validMask != mask || out.currentId != c.id || out.previousId != c.id-1)
                throw std::runtime_error("Incorrect output batch");
        }
        // Five samples per stream fit in the SDK ring. Wait only in the benchmark.
        host.ctx->Flush();
        const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        for (const auto& c : cases) {
            FxRtTiming11 t{sizeof(t)};
            int status;
            while ((status = api.pollTiming(c.stream, &t)) == FXRT_NOT_READY) {
                if (std::chrono::steady_clock::now() > until)
                    throw std::runtime_error("Missing or disjoint GPU timestamp");
                SwitchToThread();
            }
            expect(status, FXRT_OK);
            if (t.currentId != c.id || t.previousId != c.id-1 || t.validMask != (1u << (c.rate-1))-1)
                throw std::runtime_error("Timing record did not match submitted batch");
            if (round >= 0 && phases) std::cout << (c.custom ? "custom," : "fixed,");
            if (round >= 0)
                std::cout << adapter << ',' << w << ',' << h << ',' << round << ',' << c.variant << ','
                          << c.half << ',' << c.rate << ',' << t.flowMs << ',' << t.fusionMs << ','
                          << t.flowMs + t.fusionMs << '\n';
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
