// Optional GPU-only benchmark. Input file contains two tightly packed RGBA8 images.
#include "texture_host.h"
#include <array>
#include <chrono>
#include <fstream>
#include <random>

struct Timer {
    Host& host;
    ComPtr<ID3D11Query> clock, start, stop;

    explicit Timer(Host& h) : host(h) {
        D3D11_QUERY_DESC desc{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
        check(h.device->CreateQuery(&desc, &clock));
        desc.Query = D3D11_QUERY_TIMESTAMP;
        check(h.device->CreateQuery(&desc, &start));
        check(h.device->CreateQuery(&desc, &stop));
    }

    template<class T> T read(ID3D11Query* q) {
        T result{};
        auto until = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        HRESULT hr;
        while ((hr = host.ctx->GetData(q, &result, sizeof(result), D3D11_ASYNC_GETDATA_DONOTFLUSH)) == S_FALSE) {
            if (std::chrono::steady_clock::now() > until) throw std::runtime_error("GPU timer timeout");
            SwitchToThread();
        }
        check(hr);
        return result;
    }

    void begin() {
        host.ctx->Begin(clock.Get());
        host.ctx->End(start.Get());
    }

    double end() {
        host.ctx->End(stop.Get());
        host.ctx->End(clock.Get());
        host.ctx->Flush();
        auto freq = read<D3D11_QUERY_DATA_TIMESTAMP_DISJOINT>(clock.Get());
        auto a = read<UINT64>(start.Get()), b = read<UINT64>(stop.Get());
        if (freq.Disjoint || !freq.Frequency || b < a) throw std::runtime_error("Invalid timestamp");
        return double(b - a) * 1000.0 / double(freq.Frequency);
    }
};

int wmain(int argc, wchar_t** argv) try {
    if (argc != 7)
        throw std::invalid_argument("Usage: frayxel_selection_bench adapter width height pair.rgba half|full rounds");
    const UINT index = std::stoul(argv[1]), w = std::stoul(argv[2]), h = std::stoul(argv[3]);
    const std::wstring mode = argv[5];
    const int rounds = std::stoi(argv[6]);
    if (std::min(w,h) < 32 || std::max(w,h) > 16384 || (mode != L"half" && mode != L"full") || rounds < 0)
        throw std::invalid_argument("Invalid dimensions, mode or iteration count");
    Host host(FX_SHADER_STANDARD, index);
    std::wcerr << fxAdapter(host.direct.get()) << L'\n';
    for (auto* context : {host.direct.get(), host.memory.get()})
        if (fxSetLuma8(context, 1) || fxSetHalfFlow(context, mode == L"half"))
            throw std::runtime_error(fxLastError());
    Pair pair(host, w, h);
    Pixels a(size_t(w)*h*4), b(a.size());
    std::ifstream input(argv[4], std::ios::binary);
    if (!input.read(reinterpret_cast<char*>(a.data()), a.size()) ||
        !input.read(reinterpret_cast<char*>(b.data()), b.size()) || input.peek() != EOF)
        throw std::runtime_error("Expected two RGBA8 frames");
    pair.upload(a, b);
    ComPtr<ID3D11Texture2D> targets[3]{pair.target};
    ComPtr<ID3D11UnorderedAccessView> views[3]{pair.output};
    D3D11_TEXTURE2D_DESC desc{};
    pair.target->GetDesc(&desc);
    for (UINT i = 1; i < 3; ++i) {
        check(host.device->CreateTexture2D(&desc, nullptr, &targets[i]));
        check(host.device->CreateUnorderedAccessView(targets[i].Get(), nullptr, &views[i]));
    }
    // Mask zero denotes the legacy full-batch API, not an empty selection.
    struct Case { UINT n, mask; };
    std::vector<Case> cases;
    auto submit = [&](Case c) {
        ID3D11UnorderedAccessView* slots[3]{};
        for (UINT i = 0; i < c.n-1; ++i)
            if (!c.mask || (c.mask & (1u << i))) slots[i] = views[i].Get();
        auto fn = c.mask ? fxInterpolateSelectedD3D11 : fxInterpolateD3D11;
        if (fn(host.direct.get(), pair.a.Get(), pair.b.Get(), c.n, slots, c.n-1))
            throw std::runtime_error(fxLastError());
    };
    for (UINT n = 2; n <= 4; ++n) {
        Pixels expected(a.size() * (n-1));
        if (fxInterpolate(host.memory.get(), w, h, a.data(), b.data(), n, expected.data(), expected.size(), nullptr))
            throw std::runtime_error(fxLastError());
        for (UINT mask = 0; mask < (1u << (n-1)); ++mask) {
            const float zero[4]{};
            for (UINT i = 0; i < n-1; ++i) host.ctx->ClearUnorderedAccessViewFloat(views[i].Get(), zero);
            submit({n,mask});
            for (UINT i = 0; i < n-1; ++i) {
                if (mask && !(mask & (1u << i))) continue;
                auto p = expected.begin() + i*a.size();
                pair.compare(Pixels(p, p+a.size()), targets[i].Get());
            }
            cases.push_back({n,mask});
        }
    }
    if (!rounds) return 0;
    Timer timer(host);
    std::mt19937 rng(69);
    std::cout << "adapter,width,height,half,round,multiplier,mask,gpu_ms\n";
    for (int r = -8; r < rounds; ++r) {
        std::shuffle(cases.begin(), cases.end(), rng);
        for (Case c : cases) {
            timer.begin();
            submit(c);
            double ms = timer.end();
            if (r >= 0)
                std::cout << index << ',' << w << ',' << h << ',' << (mode == L"half") << ','
                          << r << ',' << c.n << ',' << c.mask << ',' << ms << '\n';
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
