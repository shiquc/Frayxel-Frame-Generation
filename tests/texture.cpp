#include "texture_host.h"

static void checkTenBit(Host& host) {
    constexpr auto format = DXGI_FORMAT_R10G10B10A2_UNORM;
    UINT flags = 99;
    if (!fxQueryFormatD3D11(host.memory.get(), format, &flags) || flags ||
        !fxQueryFormatD3D11(nullptr, format, &flags) ||
        !fxQueryFormatD3D11(host.direct.get(), format, nullptr))
        throw std::runtime_error("Invalid format query accepted");
    auto usage = [&](UINT f) {
        if (fxQueryFormatD3D11(host.direct.get(), f, &flags)) throw std::runtime_error(fxLastError());
        std::wcout << L"DXGI " << f << L" flags " << flags << L'\n';
        return flags;
    };
    constexpr UINT both = FX_SDR_INPUT | FX_SDR_OUTPUT;
    if (usage(DXGI_FORMAT_R8G8B8A8_UNORM) != both ||
        usage(DXGI_FORMAT_B8G8R8A8_UNORM) != FX_SDR_INPUT ||
        usage(DXGI_FORMAT_R8G8B8A8_UNORM_SRGB) || usage(DXGI_FORMAT_R10G10B10A2_TYPELESS) ||
        usage(DXGI_FORMAT_R16G16_FLOAT) || usage(~0u))
        throw std::runtime_error("Incorrect format capabilities");
    usage(DXGI_FORMAT_R16G16B16A16_FLOAT);
    usage(DXGI_FORMAT_R16G16B16A16_UNORM);
    if (usage(format) != both) {
        std::wcout << L"RGB10A2 texture sampling or UAV unsupported, skipping ramp\n";
        return;
    }
    Pair ramp(host, 1024, 64, false, format);
    Pixels pixels(1024*64*4);
    for (UINT i = 0; i < 1024*64; ++i) {
        UINT x = i % 1024;
        UINT value = x | ((1023-x) << 10) | (((17*x) % 1024) << 20) | (3u << 30);
        std::memcpy(pixels.data() + i*4, &value, 4);
    }
    ramp.upload(pixels, pixels);
    ID3D11UnorderedAccessView* slots[]{nullptr, nullptr, ramp.output.Get()};
    if (fxInterpolateSelectedD3D11(host.direct.get(), ramp.a.Get(), ramp.b.Get(), 4, slots, 3))
        throw std::runtime_error(fxLastError());
    ramp.compare(pixels);
}

int wmain(int argc, wchar_t** argv) try {
    if (argc < 2) return 2;
    Host host(argv[1], argc > 2 ? std::stoul(argv[2]) : 0);
    std::wcout << fxAdapter(host.direct.get()) << L'\n';
    checkTenBit(host);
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
        Pair second(host, w, h), third(host, w, h), fourth(host, w, h), fifth(host, w, h);
        ID3D11UnorderedAccessView* outputs[]{pair.output.Get(), second.output.Get(), third.output.Get(),
                                             fourth.output.Get(), fifth.output.Get()};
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
        auto selected = [&](UINT n, ID3D11UnorderedAccessView** slots, UINT count) {
            return fxInterpolateSelectedD3D11(host.direct.get(), pair.a.Get(), pair.b.Get(), n, slots, count);
        };
        ID3D11UnorderedAccessView* slots[FX_MAX_OUTPUTS]{};
        if (!selected(4, slots, 3) || !selected(3, nullptr, 2))
            throw std::runtime_error("Accepted empty selection");
        slots[1] = second.output.Get();
        if (!selected(4, slots, 2) || !selected(5, slots, 3))
            throw std::runtime_error("Accepted invalid selection size");
        for (auto* bad : {second.output.Get(), other.output.Get()}) {
            slots[2] = bad;
            if (!selected(4, slots, 3)) throw std::runtime_error("Invalid sparse outputs");
        }
        slots[2] = third.output.Get();
        if (!fxInterpolateSelectedD3D11(host.direct.get(), third.alias.Get(), pair.b.Get(), 4, slots, 3))
            throw std::runtime_error("Accepted input alias with first slot omitted");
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
            const UINT multiplier = frame == 6 ? 5 : frame == 7 ? 6 : 2 + (frame % 3);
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
            Pair* targets[]{&pair, &second, &third, &fourth, &fifth};
            for (UINT i = 0; i < multiplier - 1; ++i) {
                auto start = packed.begin() + i * a.size();
                targets[i]->compare(Pixels(start, start + a.size()));
            }
            // Clear every target so a missing dispatch cannot pass with stale data.
            const float clear[4]{};
            const Pixels blank(a.size());
            // B580 regression: frame 4 uses half flow, mixed luma and 3x.
            // Check 253x141 mask 1 and 255x141 mask 2 without any tolerance.
            for (UINT mask = 1; mask < (1u << (multiplier - 1)); ++mask) {
                for (UINT i = 0; i < multiplier - 1; ++i) {
                    host.ctx->ClearUnorderedAccessViewFloat(outputs[i], clear);
                    slots[i] = (mask & (1u << i)) ? outputs[i] : nullptr;
                }
                if (selected(multiplier, slots, multiplier - 1))
                    throw std::runtime_error(fxLastError());
                for (UINT i = 0; i < multiplier - 1; ++i) {
                    auto start = packed.begin() + i * a.size();
                    if (slots[i]) targets[i]->compare(Pixels(start, start + a.size()), nullptr, frame, mask, i);
                    else targets[i]->compare(blank, nullptr, frame, mask, i);
                }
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
