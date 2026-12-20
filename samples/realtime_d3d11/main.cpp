#include <frayxel_rt_d3d11.h>
#include <wrl/client.h>
#include <filesystem>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>

using Microsoft::WRL::ComPtr;

void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("D3D11 call failed");
}

int main() try {
    // The host retains its original frame and always presents it last.
    FxRtApi11 api{sizeof(api)};
#ifdef FRAYXEL_DYNAMIC
    wchar_t exe[32768];
    const DWORD n = GetModuleFileNameW(nullptr, exe, 32768);
    if (!n || n >= 32768) throw std::runtime_error("Cannot locate executable");
    auto path = std::filesystem::path(exe).parent_path() / L"frayxel_gpu.dll";
    std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> dll(
        LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
            LOAD_LIBRARY_SEARCH_SYSTEM32), FreeLibrary);
    auto getApi = dll ? reinterpret_cast<FxRtGetApi11Fn>(
        GetProcAddress(dll.get(), "fxGetRealtimeApiD3D11")) : nullptr;
    auto submitPhases = dll ? reinterpret_cast<FxRtSubmitPhases11Fn>(
        GetProcAddress(dll.get(), "fxSubmitPhasesD3D11")) : nullptr;
#else
    auto submitPhases = &fxSubmitPhasesD3D11;
    auto getApi = &fxGetRealtimeApiD3D11;
#endif
    const bool loaded = getApi && getApi(FXRT_ABI_V2, &api) == FXRT_OK &&
        api.abiVersion == FXRT_ABI_V2 && api.structSize >= sizeof(api) &&
        api.create && api.destroy && api.queryFormat && api.submit && api.lastError && api.reset;
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    check(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
          D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, &device, nullptr, &ctx));
    FxRtCaps caps{sizeof(caps)};
    if (!loaded || !api.getCaps || api.getCaps(device.Get(), &caps) != FXRT_OK ||
        !(caps.flags & FXRT_CAP_PHASES)) submitPhases = nullptr;
    FxRtConfig11 config{sizeof(config)};
    FxRtStream11* raw = nullptr;
    if (!loaded) std::cerr << "Missing or incompatible DLL: originals only\n";
    else if (api.create(device.Get(), &config, &raw) != FXRT_OK) std::cerr << api.lastError() << '\n';
    std::unique_ptr<FxRtStream11, decltype(api.destroy)> stream(raw, api.destroy);
    constexpr auto format = DXGI_FORMAT_R8G8B8A8_UNORM;
    uint32_t flags = 0;
    if (stream && (api.queryFormat(raw, format, &flags) != FXRT_OK ||
                   (flags & (FX_SDR_INPUT | FX_SDR_OUTPUT)) != (FX_SDR_INPUT | FX_SDR_OUTPUT)))
        stream.reset();

    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = 320;
    desc.Height = 180;
    desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
    desc.Format = format;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11Texture2D> input;
    ComPtr<ID3D11ShaderResourceView> current;
    check(device->CreateTexture2D(&desc, nullptr, &input));
    check(device->CreateShaderResourceView(input.Get(), nullptr, &current));
    ComPtr<ID3D11UnorderedAccessView> uav[FX_MAX_OUTPUTS];
    ComPtr<ID3D11ShaderResourceView> generated[FX_MAX_OUTPUTS];
    desc.BindFlags |= D3D11_BIND_UNORDERED_ACCESS;
    if (stream) for (int i = 0; i < FX_MAX_OUTPUTS; ++i) {
        ComPtr<ID3D11Texture2D> image;
        check(device->CreateTexture2D(&desc, nullptr, &image));
        check(device->CreateUnorderedAccessView(image.Get(), nullptr, &uav[i]));
        check(device->CreateShaderResourceView(image.Get(), nullptr, &generated[i]));
    }

    std::vector<uint32_t> pixels(desc.Width * desc.Height);
    uint64_t id = 0;
    unsigned total = 0;
    for (unsigned count : {1u, 1u, 3u, 0u, 2u, 1u, 1u, 4u, 5u}) {
        ++id;
        for (size_t i = 0; i < pixels.size(); ++i)
            pixels[i] = 0xff000000u | uint32_t((i + id * 5) % desc.Width) * 0x8080u;
        ctx->UpdateSubresource(input.Get(), 0, nullptr, pixels.data(), desc.Width*4, 0);
        if (stream) {
            FxRtInput11 in{sizeof(in)};
            in.current = current.Get();
            in.frameId = id;
            in.flags = id == 6 ? FXRT_RESET_BEFORE : 0;
            in.multiplier = count ? count + 1 : 2;
            in.outputMask = (1u << count) - 1;
            for (unsigned i = 0; i < count; ++i) in.outputs[i] = uav[i].Get();
            FxRtResult11 result{sizeof(result)};
            // One nonuniform batch between fixed batches, on the same stream.
            const bool custom = id == 3 && submitPhases;
            FxRtPhases times{3, {0.18f, 0.47f, 0.76f}};
            if (custom) in.multiplier = in.outputMask = 0;
            const int rc = custom ? submitPhases(stream.get(), &in, &times, &result)
                                  : api.submit(stream.get(), &in, &result);
            if (rc == FXRT_DEVICE_LOST) throw std::runtime_error("Recreate host device");
            if (rc < 0) {
                std::cerr << api.lastError() << '\n';
                stream.reset();
            } else for (unsigned i = 0; i < count; ++i) {
                if (!(result.validMask & (1u << i))) continue;
                // A presenter would sample generated[i] here, before reusing this slot.
                std::cout << "generated " << result.previousId << "->" << id << " at ";
                if (custom) std::cout << times.times[i];
                else std::cout << i+1 << "/" << in.multiplier;
                std::cout << '\n';
                ++total;
            }
        }
        std::cout << "original " << id << '\n';
    }
    std::cout << "generated total: " << total << '\n';
    return loaded && total != 16 ? 1 : 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
