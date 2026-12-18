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
        if (shader[0] == L':' && (!fxUsesEmbeddedShaders(direct.get()) || !fxUsesEmbeddedShaders(memory.get())))
            throw std::runtime_error("Expected embedded shaders on both paths");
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
    for (UINT w : {253u, 32u, 254u, 255u, 256u, 513u}) {
        UINT h = w == 513 ? 361u : std::min(w, 141u);
        const bool bgra = w == 253;
        Pair pair(host, w, h, bgra);
        if (!fxMidpointD3D11(host.direct.get(), pair.alias.Get(), pair.b.Get(), nullptr, pair.output.Get()) ||
            !fxMidpointD3D11(host.direct.get(), other.a.Get(), pair.b.Get(), nullptr, pair.output.Get()) ||
            !fxMidpointD3D11(host.memory.get(), pair.a.Get(), pair.b.Get(), nullptr, pair.output.Get()))
            throw std::runtime_error("Accepted an invalid binding");
        Pair second(host, w, h), third(host, w, h);
        ID3D11UnorderedAccessView* outputs[]{pair.output.Get(), second.output.Get(), third.output.Get()};
        auto batch = [&](UINT multiplier, UINT count) {
            return fxInterpolateD3D11(host.direct.get(), pair.a.Get(), pair.b.Get(), multiplier,
                                      outputs, count);
        };
        if (!batch(5, 3) || !batch(4, 2) || !batch(1, 0))
            throw std::runtime_error("Accepted invalid batch size");
        for (auto* invalid : {pair.output.Get(), other.output.Get(), static_cast<ID3D11UnorderedAccessView*>(nullptr)}) {
            outputs[2] = invalid;
            if (!batch(4, 3)) throw std::runtime_error("Accepted invalid last output");
        }
        outputs[2] = third.output.Get();
        if (!fxInterpolateD3D11(host.direct.get(), third.alias.Get(), pair.b.Get(), 4, outputs, 3))
            throw std::runtime_error("Accepted input alias in last output");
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
            const bool half = fxUsesEmbeddedShaders(host.direct.get()) && (frame & 4);
            if (fxSetHalfFlow(host.direct.get(), half) || fxSetHalfFlow(host.memory.get(), half))
                throw std::runtime_error(fxLastError());
            const bool wide = fxUsesEmbeddedShaders(host.direct.get()) && (frame & 2);
            if (fxSetWideMotion(host.direct.get(), wide) || fxSetWideMotion(host.memory.get(), wide))
                throw std::runtime_error(fxLastError());
            const bool sprite = fxUsesEmbeddedShaders(host.direct.get()) && w >= 253 && frame % 2;
            if (fxSetPixelArt(host.direct.get(), sprite) || fxSetPixelArt(host.memory.get(), sprite))
                throw std::runtime_error(fxLastError());
            if (sprite) {
                auto draw = [&](Pixels& data, UINT x, UINT y) {
                    std::fill(data.begin(), data.end(), 31);
                    for (UINT j = 0; j < 21; ++j)
                        for (UINT i = 0; i < 19; ++i) {
                            auto at = 4 * ((y + j)*w + x + i);
                            data[at] = 213;
                            data[at + 1] = uint8_t(120 + j);
                            data[at + 2] = uint8_t(60 + i);
                        }
                };
                draw(a, 109, 45);
                draw(b, 145, 69);
            }
            const float* model = frame % 2 ? nullptr : weights;
            if (fxMidpoint(host.memory.get(), w, h, a.data(), b.data(), model, expected.data(), nullptr))
                throw std::runtime_error(fxLastError());
            const UINT multiplier = 2 + (frame % 3);
            Pixels packed(a.size() * (multiplier - 1));
            auto interpolate = [&](size_t bytes) {
                return fxInterpolate(host.memory.get(), w, h, a.data(), b.data(), multiplier,
                                     packed.data(), bytes, nullptr);
            };
            if (!interpolate(packed.size() - 1)) throw std::runtime_error("Accepted short batch");
            if (interpolate(packed.size())) throw std::runtime_error(fxLastError());
            if (sprite) {
                for (UINT k = 1; k < multiplier; ++k) {
                    UINT x = 109 + 36*k/multiplier, y = 45 + 24*k/multiplier;
                    auto pos = (k - 1)*a.size() + 4*(y*w + x);
                    if (std::memcmp(packed.data() + pos, a.data() + 4*(45*w + 109), 3))
                        throw std::runtime_error("Wrong sprite position or colour");
                }
            }
            const size_t bytes = size_t(w) * h * 3 * (multiplier - 1);
            Pixels rgb(bytes + 2, 0xa5);
            auto interpolateRgb = [&](size_t capacity) {
                return fxInterpolateRGB(host.memory.get(), w, h, a.data(), b.data(), multiplier,
                                        rgb.data() + 1, capacity, nullptr);
            };
            if (!interpolateRgb(bytes - 1)) throw std::runtime_error("Accepted short RGB batch");
            if (interpolateRgb(bytes)) throw std::runtime_error(fxLastError());
            if (rgb.front() != 0xa5 || rgb.back() != 0xa5)
                throw std::runtime_error("Wrote past RGB output");
            for (size_t i = 0; i < bytes / 3; ++i)
                if (std::memcmp(rgb.data() + 1 + 3*i, packed.data() + 4*i, 3))
                    throw std::runtime_error("RGB and RGBA outputs differ");
            // RGB calls also seed the RGBA continuation path. A rejected
            // request must leave the previous endpoint available for retry.
            if (!fxInterpolateNext(host.memory.get(), w, h, a.data(), multiplier,
                                   packed.data(), packed.size()-1, nullptr))
                throw std::runtime_error("Accepted short sequence output");
            Pixels back(packed.size());
            if (fxInterpolateNext(host.memory.get(), w, h, a.data(), multiplier,
                                  back.data(), back.size(), nullptr) ||
                fxInterpolateNextRGB(host.memory.get(), w, h, b.data(), multiplier,
                                     rgb.data()+1, bytes, nullptr))
                throw std::runtime_error(fxLastError());
            for (size_t i = 0; i < bytes / 3; ++i)
                if (std::memcmp(rgb.data()+1+3*i, packed.data()+4*i, 3))
                    throw std::runtime_error("Sequential RGB does not match the original batch");
            Pixels reverse(back.size());
            if (fxInterpolate(host.memory.get(), w, h, b.data(), a.data(), multiplier,
                              reverse.data(), reverse.size(), nullptr) || back != reverse)
                throw std::runtime_error("Sequential RGBA does not match reversed pair");
            if (bgra)
                for (size_t i = 0; i < b.size(); i += 4) std::swap(b[i], b[i+2]);
            pair.upload(a, b);
            pair.submit(model);
            ComPtr<ID3D11ShaderResourceView> restored;
            host.ctx->CSGetShaderResources(0, 1, &restored);
            if (restored.Get() != other.a.Get()) throw std::runtime_error("Host SRV changed");
            pair.compare(expected);
            if (batch(multiplier, multiplier - 1)) throw std::runtime_error(fxLastError());
            Pair* targets[]{&pair, &second, &third};
            for (UINT i = 0; i < multiplier - 1; ++i) {
                auto start = packed.begin() + i * a.size();
                targets[i]->compare(Pixels(start, start + a.size()));
            }
            restored.Reset();
            host.ctx->CSGetShaderResources(0, 1, &restored);
            if (restored.Get() != other.a.Get()) throw std::runtime_error("Batch changed host SRV");
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
