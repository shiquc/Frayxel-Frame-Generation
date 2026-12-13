#include "frayxel.h"

#include <d3d11.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;
namespace {
thread_local std::string lastError;

void check(HRESULT hr, const char* operation) {
    if (FAILED(hr)) {
        throw std::runtime_error(std::string(operation) + " HRESULT=" + std::to_string(hr));
    }
}

struct Texture {
    ComPtr<ID3D11Texture2D> resource;
    ComPtr<ID3D11ShaderResourceView> srv;
    ComPtr<ID3D11UnorderedAccessView> uav;

    Texture(ID3D11Device* device, UINT w, UINT h, DXGI_FORMAT format, UINT flags) {
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = w;
        desc.Height = h;
        desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
        desc.Format = format;
        desc.BindFlags = flags;
        if (!flags) {
            desc.Usage = D3D11_USAGE_STAGING;
            desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        }
        check(device->CreateTexture2D(&desc, nullptr, &resource), "Texture");
        if (flags & D3D11_BIND_SHADER_RESOURCE)
            check(device->CreateShaderResourceView(resource.Get(), nullptr, &srv), "Texture SRV");
        if (flags & D3D11_BIND_UNORDERED_ACCESS)
            check(device->CreateUnorderedAccessView(resource.Get(), nullptr, &uav), "Texture UAV");
    }
};

constexpr UINT readWrite = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_UNORDERED_ACCESS;
constexpr DXGI_FORMAT rgba = DXGI_FORMAT_R8G8B8A8_UNORM;
struct Level {
    UINT width, height;
    Texture luma, flow;
    Level(ID3D11Device* device, UINT w, UINT h)
        : width(w), height(h), luma(device, w, h, DXGI_FORMAT_R16G16_FLOAT, readWrite),
          flow(device, (w+3)/4, (h+3)/4, DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite) {}
};

struct Frames {
    Texture a, b, output, staging;
    std::vector<Level> levels;

    Frames(ID3D11Device* d, UINT w, UINT h)
        : a(d, w, h, rgba, D3D11_BIND_SHADER_RESOURCE),
          b(d, w, h, rgba, D3D11_BIND_SHADER_RESOURCE),
          output(d, w, h, rgba, D3D11_BIND_UNORDERED_ACCESS),
          staging(d, w, h, rgba, 0) {
        for (;;) {
            levels.emplace_back(d, w, h);
            if (levels.size() == 6 || std::min(w,h) < 40) break;
            w = (w+1)/2;
            h = (h+1)/2;
        }
    }
};

struct Settings {
    UINT width, height, coarsest, passValue;
    float weights[124];
};
static_assert(sizeof(Settings) == 512);

ComPtr<ID3D11Buffer> buffer(ID3D11Device* device, UINT bytes, UINT flags, UINT stride = 0,
                            const void* initial = nullptr) {
    D3D11_BUFFER_DESC desc{};
    desc.ByteWidth = bytes;
    desc.BindFlags = flags;
    if (!flags) {
        desc.Usage = D3D11_USAGE_STAGING;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    } else if (stride) {
        desc.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
        desc.StructureByteStride = stride;
    }
    D3D11_SUBRESOURCE_DATA data{initial, 0, 0};
    ComPtr<ID3D11Buffer> result;
    check(device->CreateBuffer(&desc, initial ? &data : nullptr, &result), "Buffer");
    return result;
}

struct Readback {
    ID3D11DeviceContext* context;
    ID3D11Resource* resource;
    D3D11_MAPPED_SUBRESOURCE mapped{};

    Readback(ID3D11DeviceContext* ctx, ID3D11Resource* staging, ID3D11Resource* source)
        : context(ctx), resource(staging) {
        context->CopyResource(staging, source);
        check(context->Map(staging, 0, D3D11_MAP_READ, 0, &mapped), "Readback");
    }
    ~Readback() { context->Unmap(resource, 0); }
};

ComPtr<IDXGIAdapter1> selectAdapter(int index, std::wstring& name) {
    ComPtr<IDXGIFactory1> factory;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)), "DXGI");
    ComPtr<IDXGIAdapter1> selected;
    SIZE_T best = 0;
    for (UINT i = 0;; ++i) {
        ComPtr<IDXGIAdapter1> adapter;
        HRESULT hr = factory->EnumAdapters1(i, &adapter);
        if (hr == DXGI_ERROR_NOT_FOUND) break;
        check(hr, "Enumerate adapters");
        DXGI_ADAPTER_DESC1 desc{};
        check(adapter->GetDesc1(&desc), "Adapter description");
        if (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) continue;
        if (index == -1 ? (!selected || desc.DedicatedVideoMemory > best) : int(i) == index) {
            selected = adapter;
            name = desc.Description;
            best = desc.DedicatedVideoMemory;
        }
    }
    if (!selected) throw std::runtime_error("Requested hardware adapter unavailable");
    return selected;
}
} // namespace

struct FxContext {
    std::wstring name;
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    ComPtr<ID3D11ComputeShader> luminance, shrink, estimate, compose, gather;
    ComPtr<ID3D11SamplerState> sampler;
    ComPtr<ID3D11Buffer> constants;
    ComPtr<ID3D11Query> disjoint;
    std::array<ComPtr<ID3D11Query>, 3> stamps;
    std::unique_ptr<Frames> frames;

    FxContext(const wchar_t* file, int index) {
        if (!file) throw std::invalid_argument("Missing shader path");
        auto adapter = selectAdapter(index, name);
        const D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
        check(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, &level, 1,
                                D3D11_SDK_VERSION, &device, nullptr, &ctx), "D3D11 device");
        auto compile = [&](const char* entry, ComPtr<ID3D11ComputeShader>& shader) {
            ComPtr<ID3DBlob> code, diagnostics;
            HRESULT hr = D3DCompileFromFile(file, nullptr, nullptr, entry, "cs_5_0",
                                             D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &diagnostics);
            if (FAILED(hr) && diagnostics)
                throw std::runtime_error(static_cast<const char*>(diagnostics->GetBufferPointer()));
            check(hr, entry);
            check(device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
                                               nullptr, &shader), entry);
        };
        compile("luminance", luminance);
        compile("shrink", shrink);
        compile("estimate", estimate);
        compile("compose", compose);
        compile("gather", gather);
        constants = buffer(device.Get(), sizeof(Settings), D3D11_BIND_CONSTANT_BUFFER);
        ctx->CSSetConstantBuffers(0, 1, constants.GetAddressOf());
        D3D11_SAMPLER_DESC desc{};
        desc.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        desc.AddressU = desc.AddressV = desc.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        desc.MaxLOD = D3D11_FLOAT32_MAX;
        check(device->CreateSamplerState(&desc, &sampler), "Linear sampler");
        ctx->CSSetSamplers(0, 1, sampler.GetAddressOf());
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
        check(device->CreateQuery(&q, &disjoint), "Clock frequency");
        q.Query = D3D11_QUERY_TIMESTAMP;
        for (auto& stamp : stamps) check(device->CreateQuery(&q, &stamp), "GPU timestamp");
    }

    void run(ID3D11ComputeShader* shader, const Settings& settings, UINT x, UINT y,
             ID3D11ShaderResourceView* luma, ID3D11ShaderResourceView* flow,
             UINT slot, ID3D11UnorderedAccessView* target, ID3D11ShaderResourceView* indices = nullptr) {
        ctx->UpdateSubresource(constants.Get(), 0, nullptr, &settings, 0, 0);
        ID3D11ShaderResourceView* inputs[]{frames->a.srv.Get(), frames->b.srv.Get(), luma, flow, indices};
        ctx->CSSetShaderResources(0, 5, inputs);
        ctx->CSSetUnorderedAccessViews(slot, 1, &target, nullptr);
        ctx->CSSetShader(shader, nullptr, 0);
        ctx->Dispatch(x, y, 1);
        ID3D11UnorderedAccessView* empty = nullptr;
        ctx->CSSetUnorderedAccessViews(slot, 1, &empty, nullptr);
        ID3D11ShaderResourceView* clear[5]{};
        ctx->CSSetShaderResources(0, 5, clear);
    }

    void prepare(UINT w, UINT h, const uint8_t* a, const uint8_t* b, bool timed) {
        if (!a || !b || std::min(w,h) < 32 || std::max(w,h) > 16384)
            throw std::invalid_argument("Invalid source images");
        if (!frames || frames->levels[0].width != w || frames->levels[0].height != h)
            frames = std::make_unique<Frames>(device.Get(), w, h);
        ctx->UpdateSubresource(frames->a.resource.Get(), 0, nullptr, a, w * 4, 0);
        ctx->UpdateSubresource(frames->b.resource.Get(), 0, nullptr, b, w * 4, 0);
        if (timed) {
            ctx->Begin(disjoint.Get());
            ctx->End(stamps[0].Get());
        }
        ID3D11ShaderResourceView* previous = nullptr;
        for (auto& level : frames->levels) {
            Settings settings{level.width, level.height, 0, 0, {}};
            run(previous ? shrink.Get() : luminance.Get(), settings, (level.width+7)/8,
                (level.height+7)/8, previous, nullptr, 0, level.luma.uav.Get());
            previous = level.luma.srv.Get();
        }
        ID3D11ShaderResourceView* coarse = nullptr;
        for (auto it = frames->levels.rbegin(); it != frames->levels.rend(); ++it) {
            Settings settings{it->width, it->height, coarse ? 0u : 1u, 0, {}};
            run(estimate.Get(), settings, (it->width+31)/32, (it->height+31)/32,
                it->luma.srv.Get(), coarse, 1, it->flow.uav.Get());
            coarse = it->flow.srv.Get();
        }
        if (timed) ctx->End(stamps[1].Get());
    }

    void readTiming(FxTiming& timing) {
        timing = {-1, -1};
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        if (ctx->GetData(disjoint.Get(), &clock, sizeof(clock), 0) != S_OK ||
            clock.Disjoint || !clock.Frequency) return;
        UINT64 ticks[3]{};
        for (int i = 0; i < 3; ++i)
            if (ctx->GetData(stamps[i].Get(), &ticks[i], sizeof(UINT64), 0) != S_OK) return;
        double scale = 1000.0 / double(clock.Frequency);
        timing = {double(ticks[1] - ticks[0]) * scale, double(ticks[2] - ticks[1]) * scale};
    }
};

FxContext* fxCreate(const wchar_t* shader, int adapter) {
    try {
        return new FxContext(shader, adapter);
    } catch (const std::exception& error) {
        lastError = error.what();
        return nullptr;
    }
}

const wchar_t* fxAdapter(FxContext* context) { return context ? context->name.c_str() : L""; }
const char* fxLastError() { return lastError.c_str(); }
void fxDestroy(FxContext* context) { delete context; }

int fxMidpoint(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
               const float* weights, uint8_t* result, FxTiming* timing) {
    try {
        if (!context || !result) throw std::invalid_argument("Missing context or output");
        Settings settings{w, h, 0, weights ? 0u : 1u, {}};
        if (weights) {
            for (int i = 0; i < 121; ++i) {
                if (!std::isfinite(weights[i])) throw std::invalid_argument("Non-finite model weight");
                settings.weights[i] = weights[i];
            }
        }
        auto& gpu = *context;
        gpu.prepare(w, h, a, b, timing != nullptr);
        auto& frames = *gpu.frames;
        gpu.run(gpu.compose.Get(), settings, (w+7)/8, (h+7)/8, nullptr,
                frames.levels.front().flow.srv.Get(), 2, frames.output.uav.Get());
        if (timing) {
            gpu.ctx->End(gpu.stamps[2].Get());
            gpu.ctx->End(gpu.disjoint.Get());
        }
        Readback data(gpu.ctx.Get(), frames.staging.resource.Get(), frames.output.resource.Get());
        for (UINT y = 0; y < h; ++y) {
            const auto* row = static_cast<uint8_t*>(data.mapped.pData) + size_t(y) * data.mapped.RowPitch;
            std::memcpy(result + size_t(y) * w * 4, row, w * 4);
        }
        if (timing) gpu.readTiming(*timing);
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxSamples(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
              const uint32_t* indices, UINT count, float* records) {
    try {
        if (!context || !records || !indices || count == 0 || count > 65536)
            throw std::invalid_argument("Expected 1 to 65536 sample locations");
        for (UINT i = 0; i < count; ++i)
            if (indices[i] >= size_t(w) * h) throw std::invalid_argument("Sample outside frame");
        auto& gpu = *context;
        auto* device = gpu.device.Get();
        constexpr UINT stride = 25 * sizeof(float);
        auto input = buffer(device, count * 4, D3D11_BIND_SHADER_RESOURCE, 4, indices);
        auto output = buffer(device, count * stride, D3D11_BIND_UNORDERED_ACCESS, stride);
        auto staging = buffer(device, count * stride, 0);
        ComPtr<ID3D11ShaderResourceView> srv;
        ComPtr<ID3D11UnorderedAccessView> uav;
        check(device->CreateShaderResourceView(input.Get(), nullptr, &srv), "Index buffer SRV");
        check(device->CreateUnorderedAccessView(output.Get(), nullptr, &uav), "Sample buffer UAV");
        gpu.prepare(w, h, a, b, false);
        Settings settings{w, h, 0, count, {}};
        gpu.run(gpu.gather.Get(), settings, (count+63)/64, 1, nullptr,
                gpu.frames->levels.front().flow.srv.Get(), 3, uav.Get(), srv.Get());
        Readback data(gpu.ctx.Get(), staging.Get(), output.Get());
        std::memcpy(records, data.mapped.pData, count * stride);
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}
