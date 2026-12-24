#pragma once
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

inline void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("D3D11 failure " + std::to_string(hr));
}

struct Host {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    Context direct{nullptr, fxDestroy}, memory{nullptr, fxDestroy};

    Host(const wchar_t* shader, UINT index, UINT flags = 0) {
        ComPtr<IDXGIFactory1> factory;
        ComPtr<IDXGIAdapter1> adapter;
        check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        check(factory->EnumAdapters1(index, &adapter));
        check(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr,
              D3D11_CREATE_DEVICE_BGRA_SUPPORT | flags, nullptr, 0, D3D11_SDK_VERSION,
              &device, nullptr, &ctx));
        direct.reset(fxCreateD3D11(shader, device.Get()));
        if (!direct) throw std::runtime_error(fxLastError());
        memory.reset(fxCreate(shader, index));
        if (!memory) throw std::runtime_error(fxLastError());
        if (shader[0] == L':' && (!fxUsesEmbeddedShaders(direct.get()) || !fxUsesEmbeddedShaders(memory.get())))
            throw std::runtime_error("Expected embedded shaders on both paths");
    }
};

struct Pair {
    Host& host;
    UINT w, h, bpp;
    ComPtr<ID3D11Texture2D> left, right, target, staging;
    ComPtr<ID3D11ShaderResourceView> a, b, alias;
    ComPtr<ID3D11UnorderedAccessView> output;

    Pair(Host& host, UINT w, UINT h, bool bgra = false,
         DXGI_FORMAT format = DXGI_FORMAT_R8G8B8A8_UNORM) : host(host), w(w), h(h) {
        auto* device = host.device.Get();
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = w;
        desc.Height = h;
        desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
        desc.Format = format;
        bpp = format == DXGI_FORMAT_R16G16B16A16_FLOAT ? 8 : 4;
        desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        check(device->CreateTexture2D(&desc, nullptr, &left));
        check(device->CreateShaderResourceView(left.Get(), nullptr, &a));
        if (bgra) desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        check(device->CreateTexture2D(&desc, nullptr, &right));
        check(device->CreateShaderResourceView(right.Get(), nullptr, &b));
        desc.Format = format;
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
        host.ctx->UpdateSubresource(left.Get(), 0, nullptr, x.data(), w * bpp, 0);
        host.ctx->UpdateSubresource(right.Get(), 0, nullptr, y.data(), w * bpp, 0);
    }

    void submit(const float* weights) {
        if (fxMidpointD3D11(host.direct.get(), a.Get(), b.Get(), weights, output.Get()))
            throw std::runtime_error(fxLastError());
    }

    void compare(const Pixels& expected, ID3D11Texture2D* source = nullptr,
                 int frame = -1, UINT mask = 0, UINT slot = 0) {
        host.ctx->CopyResource(staging.Get(), source ? source : target.Get());
        D3D11_MAPPED_SUBRESOURCE data{};
        check(host.ctx->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &data));
        size_t differences = 0;
        UINT worst = 0, x = 0, y = 0, channel = 0;
        for (UINT i = 0; i < h; ++i) {
            auto* row = static_cast<uint8_t*>(data.pData) + i * data.RowPitch;
            auto* ref = expected.data() + i * w * bpp;
            if (!std::memcmp(row, ref, w * bpp)) continue;
            for (UINT j = 0; j < w*bpp; ++j) {
                if (row[j] == ref[j]) continue;
                ++differences;
                UINT delta = row[j] > ref[j] ? row[j] - ref[j] : ref[j] - row[j];
                if (delta > worst) {
                    worst = delta;
                    x = j/bpp;
                    y = i;
                    channel = j%bpp;
                }
            }
        }
        host.ctx->Unmap(staging.Get(), 0);
        if (differences) {
            std::cerr << w << "x" << h << " frame=" << frame << " mask=" << mask << " slot=" << slot
                      << " differing bytes=" << differences << " max=" << worst << " at "
                      << x << "," << y << " channel=" << channel << '\n';
            throw std::runtime_error("Textures and packed RGBA differ");
        }
    }
};
