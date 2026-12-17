#include "frayxel.h"
#include <d3d11.h>
#include <wrl/client.h>
#include <algorithm>
#include <cstring>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;
using Pixels = std::vector<uint8_t>;
using Context = std::unique_ptr<FxContext, decltype(&fxDestroy)>;

void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("D3D11 failure " + std::to_string(hr));
}

struct Host {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    Context direct{nullptr, fxDestroy}, memory{nullptr, fxDestroy};

    Host(const wchar_t* shader, UINT index) {
        ComPtr<IDXGIFactory1> factory;
        ComPtr<IDXGIAdapter1> adapter;
        check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        check(factory->EnumAdapters1(index, &adapter));
        check(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr,
              D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
              &device, nullptr, &ctx));
        direct.reset(fxCreateD3D11(shader, device.Get()));
        if (!direct) throw std::runtime_error(fxLastError());
        memory.reset(fxCreate(shader, index));
        if (!memory) throw std::runtime_error(fxLastError());
    }
};

struct Pair {
    Host& host;
    UINT w, h;
    ComPtr<ID3D11Texture2D> left, right, target, staging;
    ComPtr<ID3D11ShaderResourceView> a, b, alias;
    ComPtr<ID3D11UnorderedAccessView> output;

    Pair(Host& host, UINT w, UINT h, bool bgra = false) : host(host), w(w), h(h) {
        auto* device = host.device.Get();
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = w;
        desc.Height = h;
        desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
        desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        check(device->CreateTexture2D(&desc, nullptr, &left));
        check(device->CreateShaderResourceView(left.Get(), nullptr, &a));
        if (bgra) desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        check(device->CreateTexture2D(&desc, nullptr, &right));
        check(device->CreateShaderResourceView(right.Get(), nullptr, &b));
        desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        desc.BindFlags |= D3D11_BIND_UNORDERED_ACCESS;
        check(device->CreateTexture2D(&desc, nullptr, &target));
        check(device->CreateUnorderedAccessView(target.Get(), nullptr, &output));
        check(device->CreateShaderResourceView(target.Get(), nullptr, &alias));
        desc.BindFlags = 0;
        desc.Usage = D3D11_USAGE_STAGING;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        check(device->CreateTexture2D(&desc, nullptr, &staging));
    }

    void upload(const Pixels& x, const Pixels& y) {
        host.ctx->UpdateSubresource(left.Get(), 0, nullptr, x.data(), w * 4, 0);
        host.ctx->UpdateSubresource(right.Get(), 0, nullptr, y.data(), w * 4, 0);
    }

    void submit(const float* weights) {
        if (fxMidpointD3D11(host.direct.get(), a.Get(), b.Get(), weights, output.Get()))
            throw std::runtime_error(fxLastError());
    }

    void compare(const Pixels& expected) {
        host.ctx->CopyResource(staging.Get(), target.Get());
        D3D11_MAPPED_SUBRESOURCE data{};
        check(host.ctx->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &data));
        bool same = true;
        for (UINT i = 0; i < h; ++i) {
            auto* row = static_cast<uint8_t*>(data.pData) + i * data.RowPitch;
            same &= std::memcmp(row, expected.data() + i * w * 4, w * 4) == 0;
        }
        host.ctx->Unmap(staging.Get(), 0);
        if (!same) throw std::runtime_error("Textures and packed RGBA differ");
    }
};

int wmain(int argc, wchar_t** argv) try {
    if (argc < 2) return 2;
    Host host(argv[1], argc > 2 ? std::stoul(argv[2]) : 0);
    std::wcout << fxAdapter(host.direct.get()) << L'\n';
    Pair other(host, 64, 64);
    host.ctx->CSSetShaderResources(0, 1, other.a.GetAddressOf());
    float weights[121]{};
    weights[0] = weights[108] = weights[120] = 1;
    for (UINT w : {253u, 32u, 256u, 513u}) {
        UINT h = w == 513 ? 361u : std::min(w, 141u);
        const bool bgra = w == 253;
        Pair pair(host, w, h, bgra);
        if (!fxMidpointD3D11(host.direct.get(), pair.alias.Get(), pair.b.Get(), nullptr, pair.output.Get()) ||
            !fxMidpointD3D11(host.direct.get(), other.a.Get(), pair.b.Get(), nullptr, pair.output.Get()) ||
            !fxMidpointD3D11(host.memory.get(), pair.a.Get(), pair.b.Get(), nullptr, pair.output.Get()))
            throw std::runtime_error("Accepted an invalid binding");
        Pixels a(w*h*4), b(a.size()), expected(a.size());
        // The largest case crosses the mixed-precision boundary. Switch back
        // without changing dimensions to exercise cached texture replacement.
        constexpr int modes[] = {FX_LUMA_FLOAT16, FX_LUMA_UNORM8, FX_LUMA_MIXED, FX_LUMA_FLOAT16};
        for (int frame = 0; frame < 8; ++frame) {
            const int mode = modes[frame / 2];
            if (fxSetLumaMode(host.direct.get(), mode) || fxSetLumaMode(host.memory.get(), mode))
                throw std::runtime_error(fxLastError());
            for (size_t i = 0; i < a.size(); ++i) {
                a[i] = uint8_t(i * 13 + i / 17 + frame);
                b[i] = uint8_t(i * 7 + i / 31 + frame * 23);
            }
            const float* model = frame % 2 ? nullptr : weights;
            if (fxMidpoint(host.memory.get(), w, h, a.data(), b.data(), model, expected.data(), nullptr))
                throw std::runtime_error(fxLastError());
            if (bgra)
                for (size_t i = 0; i < b.size(); i += 4) std::swap(b[i], b[i+2]);
            pair.upload(a, b);
            pair.submit(model);
            ComPtr<ID3D11ShaderResourceView> restored;
            host.ctx->CSGetShaderResources(0, 1, &restored);
            if (restored.Get() != other.a.Get()) throw std::runtime_error("Host SRV changed");
            pair.compare(expected);
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
