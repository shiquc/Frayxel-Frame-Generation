// Optional DXGI memory comparison for the 4x memory API. The driver can
// retain allocations, so measure one layout and resolution per process.
#include "frayxel.h"
#include <dxgi1_4.h>
#include <wrl/client.h>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;

static void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("DXGI failure " + std::to_string(hr));
}

static void sample(IDXGIAdapter3* adapter, unsigned batch) {
    std::cout << batch;
    for (auto segment : {DXGI_MEMORY_SEGMENT_GROUP_LOCAL, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL}) {
        DXGI_QUERY_VIDEO_MEMORY_INFO info{};
        check(adapter->QueryVideoMemoryInfo(0, segment, &info));
        std::cout << ',' << info.CurrentUsage;
    }
    std::cout << '\n';
}

int main(int argc, char** argv) try {
    if (argc < 3 || argc > 5 || (std::string(argv[1]) != "rgb" && std::string(argv[1]) != "rgba") ||
        (std::string(argv[2]) != "1080" && std::string(argv[2]) != "2160"))
        throw std::invalid_argument("Usage: frayxel_memory_test rgb|rgba 1080|2160 [adapter] [half|switch]");
    const bool rgb = std::string(argv[1]) == "rgb";
    const UINT h = std::stoul(argv[2]), w = h * 16 / 9;
    const int index = argc >= 4 ? std::stoi(argv[3]) : 0;
    const std::string mode = argc == 5 ? argv[4] : "full";
    if (mode != "full" && mode != "half" && mode != "switch")
        throw std::invalid_argument("Expected full, half or switch");
    if (index < 0) throw std::invalid_argument("Specify a non-negative adapter index");

    ComPtr<IDXGIFactory1> factory;
    ComPtr<IDXGIAdapter1> selected;
    ComPtr<IDXGIAdapter3> adapter;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    check(factory->EnumAdapters1(index, &selected));
    check(selected.As(&adapter));
    std::unique_ptr<FxContext, decltype(&fxDestroy)> gpu(fxCreate(FX_SHADER_STANDARD, index), fxDestroy);
    if (!gpu || fxSetLuma8(gpu.get(), 1)) throw std::runtime_error(fxLastError());
    if (mode == "half" && fxSetHalfFlow(gpu.get(), 1)) throw std::runtime_error(fxLastError());
    std::wcerr << fxAdapter(gpu.get()) << L'\n';
    std::vector<uint8_t> a(w*h*4), b(a.size()), out(w*h*3*(rgb ? 3 : 4));
    for (size_t i = 0; i < a.size(); ++i) {
        a[i] = uint8_t(i/613 + i*19);
        b[i] = uint8_t(i/251 + i*13);
    }
    const auto interpolate = rgb ? fxInterpolateRGB : fxInterpolate;
    std::cout << "batch,local_bytes,non_local_bytes\n";
    sample(adapter.Get(), 0);
    for (unsigned i = 1; i <= 16; ++i) {
        if (mode == "switch" && i == 5 && fxSetHalfFlow(gpu.get(), 1))
            throw std::runtime_error(fxLastError());
        if (interpolate(gpu.get(), w, h, a.data(), b.data(), 4, out.data(), out.size(), nullptr))
            throw std::runtime_error(fxLastError());
        if (i == 4 || i == 16) sample(adapter.Get(), i);
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
