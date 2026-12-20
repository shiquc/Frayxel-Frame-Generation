// Independent V2 streams on one immediate context. Read back only before timing.
#include "texture_host.h"
#include "frayxel_rt_d3d11.h"
#include "phase_cases.h"
#include <chrono>
#include <fstream>
#include <random>

struct Version {
    FxRtApi11 api{sizeof(api)};
    FxRtSubmitPhases11Fn phases{};
};

int wmain(int argc, wchar_t** argv) try {
    if (argc != 6) throw std::runtime_error("adapter width height pair.rgba rounds");
    UINT adapter = std::stoul(argv[1]), w = std::stoul(argv[2]), h = std::stoul(argv[3]);
    int rounds = std::stoi(argv[5]);
    std::ifstream file(argv[4], std::ios::binary);
    Pixels a(size_t(w)*h*4), b(a.size());
    if (!file.read((char*)a.data(), a.size()).read((char*)b.data(), b.size()) || file.peek()!=EOF)
        throw std::runtime_error("Expected two RGBA8 frames");
    Host host(FX_SHADER_STANDARD, adapter);
    Pair pair(host, w, h);
    pair.upload(a, b);
    Version v[2];
    HMODULE dll = LoadLibraryExW(L"tile.dll", nullptr, LOAD_LIBRARY_SEARCH_APPLICATION_DIR |
                                  LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!dll) throw std::runtime_error("Cannot load tile.dll");
    auto get = reinterpret_cast<FxRtGetApi11Fn>(GetProcAddress(dll, "fxGetRealtimeApiD3D11"));
    v[0].phases = fxSubmitPhasesD3D11;
    v[1].phases = reinterpret_cast<FxRtSubmitPhases11Fn>(GetProcAddress(dll, "fxSubmitPhasesD3D11"));
    if (!get || !v[1].phases || fxGetRealtimeApiD3D11(FXRT_ABI_V2, &v[0].api) ||
        get(FXRT_ABI_V2, &v[1].api) || v[0].api.submit == v[1].api.submit)
        throw std::runtime_error("Expected two different V2 libraries");
    ComPtr<ID3D11Texture2D> images[5];
    ComPtr<ID3D11UnorderedAccessView> views[5];
    D3D11_TEXTURE2D_DESC desc{};
    pair.target->GetDesc(&desc);
    for (int i=0; i<5; ++i) {
        check(host.device->CreateTexture2D(&desc, nullptr, &images[i]));
        check(host.device->CreateUnorderedAccessView(images[i].Get(), nullptr, &views[i]));
    }
    uint64_t id=0;
    std::mt19937 rng(810);
    std::cout << "adapter,width,height,fast,rate,round,tiled,flow,fusion\n";
    for (UINT fast : {0u,1u}) {
        using Stream = std::unique_ptr<FxRtStream11, decltype(v[0].api.destroy)>;
        std::vector<Stream> streams;
        for (auto& version : v) {
            FxRtConfig11 config{sizeof(config)};
            config.shaderVariant = fast ? FXRT_PERFORMANCE : FXRT_STANDARD;
            config.options = FXRT_TIMING | (fast ? FXRT_HALF_FLOW : 0);
            FxRtStream11* s = nullptr;
            if (version.api.create(host.device.Get(), &config, &s)) throw std::runtime_error(version.api.lastError());
            streams.emplace_back(s, version.api.destroy);
        }
        auto run = [&](int k, UINT n, bool custom, int round) {
            auto& api = v[k].api;
            auto s = streams[k].get();
            FxRtInput11 in{sizeof(in), FXRT_RESET_BEFORE, n, 0, ++id, 0, pair.a.Get()};
            FxRtResult11 out{sizeof(out)};
            if (api.submit(s, &in, &out) != FXRT_WARMUP) throw std::runtime_error(api.lastError());
            in.flags = 0;
            in.frameId = ++id;
            in.current = pair.b.Get();
            UINT mask = (1u << (n-1))-1;
            in.outputMask = mask;
            for (UINT i=0; i<n-1; ++i) in.outputs[i] = views[i].Get();
            if (custom) in.outputMask = in.multiplier = 0;
            int status = custom ? v[k].phases(s, &in, &phaseCases[n-2], &out) : api.submit(s, &in, &out);
            if (status || out.validMask!=mask || out.previousId!=id-1 || out.currentId!=id)
                throw std::runtime_error("Invalid output or submission failure");
            host.ctx->Flush();
            FxRtTiming11 t{sizeof(t)};
            auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
            while ((status = api.pollTiming(s, &t)) == FXRT_NOT_READY) {
                if (std::chrono::steady_clock::now()>deadline) throw std::runtime_error("GPU timeout");
                SwitchToThread();
            }
            if (status || t.currentId!=id || t.previousId!=id-1 || t.validMask!=mask ||
                !(t.flowMs>0 && t.fusionMs>0)) throw std::runtime_error("Invalid timestamps");
            if (round>=0)
                std::cout << adapter << ',' << w << ',' << h << ',' << fast << ',' << n << ','
                          << round << ',' << k << ',' << t.flowMs << ',' << t.fusionMs << '\n';
        };
        for (bool custom : {false,true}) for (UINT n : {2u,3u,4u,5u,6u}) {
            run(0,n,custom,-1);
            std::vector<Pixels> ref(n-1, Pixels(a.size()));
            for (UINT i=0; i<n-1; ++i) {
                host.ctx->CopyResource(pair.staging.Get(), images[i].Get());
                D3D11_MAPPED_SUBRESOURCE data{};
                check(host.ctx->Map(pair.staging.Get(),0,D3D11_MAP_READ,0,&data));
                for (UINT y=0; y<h; ++y)
                    std::memcpy(ref[i].data()+y*w*4, (char*)data.pData+y*data.RowPitch, w*4);
                host.ctx->Unmap(pair.staging.Get(),0);
                // Zero alpha makes any unwritten test pixel fail, even in black scenes.
                const float empty[4]{};
                host.ctx->ClearUnorderedAccessViewFloat(views[i].Get(),empty);
            }
            run(1,n,custom,-1);
            for (UINT i=0; i<n-1; ++i) pair.compare(ref[i],images[i].Get(),custom,n,i);
        }
        std::cerr << adapter << " " << w << "x" << h << " fast=" << fast << " 30 frames identical\n";
        if (!rounds) continue;
        std::vector<UINT> rates{3,4,5,6};
        for (int round=-8; round<rounds; ++round) {
            std::shuffle(rates.begin(),rates.end(),rng);
            for (UINT n : rates) {
                int first = (round+8)%2;
                run(first,n,false,round);
                run(1-first,n,false,round);
            }
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
