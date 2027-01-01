#include "frayxel.h"
#include "d3d11_batch.h"
#include "phase_times.h"
#include "shader_variants.h"
#ifdef FX_EMBED_SHADERS
#include "embedded_shaders.h"
#endif

#include <d3d11_1.h>
#include <type_traits>
#include "sdr_formats.h"
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <memory>
#include <cwchar>
#include <utility>
#include <stdexcept>
#include <string>
#include <vector>
#if defined(_M_X64) || defined(__x86_64__)
#include <emmintrin.h>
#endif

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

    Texture() = default;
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

UINT queryUsage(ID3D11Device* device, DXGI_FORMAT format) {
    UINT caps = 0;
    if (FAILED(device->CheckFormatSupport(format, &caps)) || !(caps & D3D11_FORMAT_SUPPORT_TEXTURE2D))
        return 0;
    constexpr UINT sample = D3D11_FORMAT_SUPPORT_SHADER_LOAD | D3D11_FORMAT_SUPPORT_SHADER_SAMPLE;
    UINT flags = (caps & sample) == sample ? FX_SDR_INPUT : 0;
    if (format != DXGI_FORMAT_B8G8R8A8_UNORM && (caps & D3D11_FORMAT_SUPPORT_TYPED_UNORDERED_ACCESS_VIEW)) {
        D3D11_FEATURE_DATA_FORMAT_SUPPORT2 extra{format, 0};
        // Older runtimes have no SUPPORT2 query. Retain their typed-UAV contract.
        HRESULT hr = device->CheckFeatureSupport(D3D11_FEATURE_FORMAT_SUPPORT2, &extra, sizeof(extra));
        if (hr == E_INVALIDARG || (SUCCEEDED(hr) && (extra.OutFormatSupport2 & D3D11_FORMAT_SUPPORT2_UAV_TYPED_STORE)))
            flags |= FX_SDR_OUTPUT;
    }
    return flags;
}
struct Level {
    UINT width, height;
    Texture luma, flow;
#ifdef FX_GATE_TEXTURE
    Texture alternative;
#endif
    Level(UINT w, UINT h) : width(w), height(h) {}
    Level(ID3D11Device* device, UINT w, UINT h, DXGI_FORMAT lumaFormat)
        : width(w), height(h), luma(device, w, h, lumaFormat, readWrite),
          flow(device, (w+3)/4, (h+3)/4, DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite)
#ifdef FX_GATE_TEXTURE
          , alternative(device, (w+3)/4, (h+3)/4, DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite)
#endif
    {}
};

struct Transfers {
    struct Output {
        Texture image, staging;
        Output(ID3D11Device* d, UINT w, UINT h)
            : image(d, w, h, rgba, D3D11_BIND_UNORDERED_ACCESS), staging(d, w, h, rgba, 0) {}
    };
    Texture a, b;
    std::vector<Output> outputs;
    bool hasPrevious = false;
    UINT outputWidth = 0;
    void ensureOutputs(ID3D11Device* d, UINT w, UINT h, UINT count) {
        // Cache a single layout. Switching RGB/RGBA keeps all inputs and grids.
        if (w != outputWidth) {
            outputs.clear();
            outputWidth = w;
        }
        while (outputs.size() < count) outputs.emplace_back(d, w, h);
    }
    Transfers(ID3D11Device* d, UINT w, UINT h)
        : a(d, w, h, rgba, D3D11_BIND_SHADER_RESOURCE),
          b(d, w, h, rgba, D3D11_BIND_SHADER_RESOURCE) {}
};

#ifdef FX_LINE_FLOW
struct LineFlow {
    static constexpr auto format = DXGI_FORMAT_R16G16B16A16_FLOAT;
    ComPtr<ID3D11ComputeShader> profiles, consensus, correct;
    Texture evidence, matches;

    explicit LineFlow(ID3D11Device* device)
        // 73 displacements, 8x6 tiles along each axis. Row 0 is the global fit.
        : evidence(device, 73, 96, format, readWrite), matches(device, 2, 9, format, readWrite) {
        check(device->CreateComputeShader(fxshader::lineProfiles, sizeof(fxshader::lineProfiles),
                                          nullptr, &profiles), "Line profiles");
        check(device->CreateComputeShader(fxshader::lineConsensus, sizeof(fxshader::lineConsensus),
                                          nullptr, &consensus), "Line consensus");
        check(device->CreateComputeShader(fxshader::correctLines, sizeof(fxshader::correctLines),
                                          nullptr, &correct), "Line correction");
    }
};
#endif

#ifdef FX_EMBED_RANKED_FLOW
struct FlowRefinement {
    ComPtr<ID3D11ComputeShader> search, rank, confidence, smooth;

    FlowRefinement(ID3D11Device* device, bool full) {
        check(device->CreateComputeShader(fxshader::ranked_smooth, sizeof(fxshader::ranked_smooth),
                                          nullptr, &smooth), "Flow smoothing");
        if (!full) return;
        check(device->CreateComputeShader(fxshader::ranked_search, sizeof(fxshader::ranked_search),
                                          nullptr, &search), "Coarse motion search");
        check(device->CreateComputeShader(fxshader::ranked_rank, sizeof(fxshader::ranked_rank),
                                          nullptr, &rank), "Motion ranking");
        check(device->CreateComputeShader(fxshader::ranked_confidence, sizeof(fxshader::ranked_confidence),
                                          nullptr, &confidence), "Motion confidence");
    }
};

struct RefinementGrids {
    Texture coarse, ranked, checked, smoothed;

    RefinementGrids(ID3D11Device* device, const std::vector<Level>& levels, bool full) {
        auto grid = [&](const Level& level) {
            return Texture(device, (level.width+3)/4, (level.height+3)/4,
                           DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite);
        };
        smoothed = grid(levels[1]);
        // Small inputs may have no eighth-resolution motion layer.
        if (!full || levels.size() < 4) return;
        coarse = grid(levels[3]);
        ranked = grid(levels[2]);
        checked = grid(levels[2]);
    }
};
#endif

struct Frames {
    std::unique_ptr<Transfers> transfers;
    std::vector<Level> levels;
    Texture halfSource;
#ifdef FX_EMBED_RANKED_FLOW
    std::unique_ptr<RefinementGrids> grids;
#endif
#ifdef FX_LINE_FLOW
    Texture corrected;
#endif
    int mode;

    static DXGI_FORMAT lumaFormat(int mode, size_t index) {
        const bool compact = mode == FX_LUMA_UNORM8 || (mode == FX_LUMA_MIXED && index < 4);
        return compact ? DXGI_FORMAT_R8G8_UNORM : DXGI_FORMAT_R16G16_FLOAT;
    }

    Frames(ID3D11Device* d, UINT w, UINT h, bool cpuImages, int lumaMode, bool half, bool compact)
        : mode(lumaMode) {
        if (cpuImages) transfers = std::make_unique<Transfers>(d, w, h);
        const UINT fineW = half ? (w + 1) / 2 : w, fineH = half ? (h + 1) / 2 : h;
        if (compact && std::min(fineW, fineH) >= 40)
            halfSource = Texture(d, (fineW + 1) / 2, (fineH + 1) / 2, DXGI_FORMAT_R16G16_FLOAT, readWrite);
        for (;;) {
            // Keep the original dimensions even when motion starts at level 1.
            if (half && levels.empty() && std::min(w,h) >= 40)
                levels.emplace_back(w, h);
            else if (halfSource.resource && levels.size() < (half ? 3u : 2u))
                levels.emplace_back(d, w, h, DXGI_FORMAT_R8G8_UNORM);
            else
                levels.emplace_back(d, w, h, lumaFormat(mode, levels.size()));
            if (levels.size() == 6 || std::min(w,h) < 40) break;
            w = (w+1)/2;
            h = (h+1)/2;
        }
    }

    void updateLuma(ID3D11Device* d, int next) {
        // Make all replacements before swapping, so a failed allocation
        // leaves the complete previous pyramid available for a retry.
        std::vector<Texture> replacements;
        for (size_t i = 0; i < levels.size(); ++i) {
            const auto format = lumaFormat(next, i);
            if (levels[i].luma.resource && format != lumaFormat(mode, i))
                replacements.emplace_back(d, levels[i].width, levels[i].height, format, readWrite);
        }
        size_t j = 0;
        for (size_t i = 0; i < levels.size(); ++i)
            if (levels[i].luma.resource && lumaFormat(mode, i) != lumaFormat(next, i))
                levels[i].luma = std::move(replacements[j++]);
        mode = next;
    }
};

struct Settings {
    UINT width, height, coarsest, passValue;
    float weights[124];
};
static_assert(sizeof(Settings) == 512);

Settings fusionSettings(UINT w, UINT h, const float* weights) {
    Settings settings{w, h, 0, weights ? 0u : 1u, {}};
    if (weights) {
        for (int i = 0; i < 121; ++i) {
            if (!std::isfinite(weights[i])) throw std::invalid_argument("Non-finite model weight");
            settings.weights[i] = weights[i];
        }
    }
    return settings;
}

ComPtr<ID3D11Texture2D> textureOf(ID3D11View* view, ID3D11Device* expected) {
    ComPtr<ID3D11Device> owner;
    view->GetDevice(&owner);
    if (owner.Get() != expected) throw std::invalid_argument("View belongs to another D3D11 device");
    ComPtr<ID3D11Resource> resource;
    view->GetResource(&resource);
    ComPtr<ID3D11Texture2D> texture;
    check(resource.As(&texture), "Expected Texture2D");
    return texture;
}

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

    Readback(ID3D11DeviceContext* ctx, ID3D11Resource* staging)
        : context(ctx), resource(staging) {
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
    ComPtr<ID3D11DeviceContext> immediate;
    ComPtr<ID3D11DeviceContext1> single;
    ComPtr<ID3DDeviceContextState> isolated;
    ComPtr<ID3D11ComputeShader> luminance, shrink, estimate, coarseFlow, refine, compose, composeFlow, gather;
    ComPtr<ID3D11ComputeShader> composeAt, sparse, packRgb, packRgbPair;
    ComPtr<ID3D11ComputeShader> detectCut;
    Texture cut;
    UINT color = FX_COLOR_SDR;
    ComPtr<ID3D11ComputeShader> singleTime, halfSingleTime;
    ComPtr<ID3D11ComputeShader> phaseSingle[2], phasePair[2];
    const fxshader::Bundle* bundle = nullptr;
    std::string customSource;
#ifdef FX_OPTIONAL_COMPILER
    std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> compiler{nullptr, FreeLibrary};
#endif
    ComPtr<ID3D11SamplerState> sampler;
    ComPtr<ID3D11Buffer> constants;
    ComPtr<ID3D11Query> disjoint;
    std::array<ComPtr<ID3D11Query>, 3> stamps;
    std::unique_ptr<Frames> frames;
    ComPtr<ID3D11ComputeShader> sprite, wideCoarse;
    ComPtr<ID3D11ComputeShader> halfLuma, halfRefine, halfFlow, halfPair, halfRgb, halfRgbPair;
    ComPtr<ID3D11ComputeShader> compactLuma;
#ifdef FX_EMBED_RANKED_FLOW
    std::unique_ptr<FlowRefinement> refinement;
#endif
#ifdef FX_LINE_FLOW
    std::unique_ptr<LineFlow> lines;
#endif
    bool useHalf = false;
    enum class PanMode { Automatic, Local, Wide };
    PanMode panMode = PanMode::Automatic;
    bool pixelArt = false;
    int lumaMode = FX_LUMA_FLOAT16;
    std::array<UINT, sdr::Luma> usages{};

    UINT usage(UINT format) const {
        if ((color == FX_COLOR_SCRGB && format != DXGI_FORMAT_R16G16B16A16_FLOAT) ||
            (color == FX_COLOR_HDR10_PQ && format != DXGI_FORMAT_R10G10B10A2_UNORM)) return 0;
        for (size_t i = 0; i < usages.size(); ++i)
            if (static_cast<UINT>(sdr::dxgiFormats[i]) == format) return usages[i];
        return 0;
    }

    FxContext(const wchar_t* file, int index) {
        auto adapter = selectAdapter(index, name);
        const D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
        check(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, &level, 1,
                                D3D11_SDK_VERSION, &device, nullptr, &ctx), "D3D11 device");
        initialize(file);
    }

    FxContext(const wchar_t* file, ID3D11Device* host, UINT encoding) : device(host), color(encoding) {
        if (!host || host->GetFeatureLevel() < D3D_FEATURE_LEVEL_11_0)
            throw std::invalid_argument("Expected a D3D11 device with feature level 11.0 or above");
        ComPtr<IDXGIDevice> dxgi;
        check(host->QueryInterface(IID_PPV_ARGS(&dxgi)), "DXGI device");
        ComPtr<IDXGIAdapter> adapter;
        check(dxgi->GetAdapter(&adapter), "Host adapter");
        DXGI_ADAPTER_DESC desc{};
        check(adapter->GetDesc(&desc), "Host adapter description");
        name = desc.Description;
        host->GetImmediateContext(&immediate);
        if (host->GetCreationFlags() & D3D11_CREATE_DEVICE_SINGLETHREADED) {
            ComPtr<ID3D11Device1> d1;
            check(device.As(&d1), "Single-threaded mode requires D3D11.1");
            check(immediate.As(&single), "Immediate context state isolation");
            auto level = host->GetFeatureLevel();
            check(d1->CreateDeviceContextState(D3D11_1_CREATE_DEVICE_CONTEXT_STATE_SINGLETHREADED,
                  &level, 1, D3D11_SDK_VERSION, __uuidof(ID3D11Device), nullptr, &isolated),
                  "Single-threaded context state");
            ctx = immediate;
        } else {
            check(host->CreateDeferredContext(0, &ctx), "Deferred context");
        }
        for (size_t i = 0; i < usages.size(); ++i)
            usages[i] = queryUsage(host, sdr::dxgiFormats[i]);
        initialize(file);
    }

    void loadShader(fxshader::Pass pass, ComPtr<ID3D11ComputeShader>& shader) {
        ComPtr<ID3DBlob> code;
        fxshader::Bytes bytes{};
        if (bundle) {
            bytes = color && bundle->hdr[pass].data ? bundle->hdr[pass] : bundle->passes[pass];
        } else {
#ifdef FX_OPTIONAL_COMPILER
            if (!compiler) compiler.reset(LoadLibraryExW(L"d3dcompiler_47.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32));
            auto compile = compiler ? reinterpret_cast<decltype(&D3DCompile)>(
                GetProcAddress(compiler.get(), "D3DCompile")) : nullptr;
            code = fxshader::compile(customSource, pass, false, compile);
#else
            code = fxshader::compile(customSource, pass);
#endif
            bytes = {static_cast<const unsigned char*>(code->GetBufferPointer()), code->GetBufferSize()};
        }
        check(device->CreateComputeShader(bytes.data, bytes.size, nullptr, &shader),
              fxshader::variants[pass].entry);
    }

    void ensureBatch(UINT multiplier) {
        // A custom midpoint-only shader need not implement composeAt.
        if (multiplier > 2 && !composeAt) loadShader(fxshader::Timed, composeAt);
    }

    void initialize(const wchar_t* file) {
        if (!file) throw std::invalid_argument("Missing shader path");
#ifdef FX_EMBED_SHADERS
        if (std::wcscmp(file, FX_SHADER_STANDARD) == 0) bundle = &fxshader::standard;
        if (std::wcscmp(file, FX_SHADER_PERFORMANCE) == 0) bundle = &fxshader::performance;
#endif
        if (!bundle) {
            // Snapshot the source once, including for lazy custom batch compilation.
            auto source = fxshader::readSource(file);
#ifdef FX_EMBED_SHADERS
            for (auto* candidate : {&fxshader::standard, &fxshader::performance}) {
                if (source.size() == candidate->source.size &&
                    !std::memcmp(source.data(), candidate->source.data, source.size())) {
                    bundle = candidate;
                    break;
                }
            }
#endif
            if (!bundle) customSource = std::move(source);
        }
        if (color && (!bundle || color > FX_COLOR_HDR10_PQ))
            throw std::invalid_argument("Invalid color encoding or HDR without embedded shaders");
        loadShader(fxshader::Luma, luminance);
        loadShader(fxshader::Shrink, shrink);
        loadShader(fxshader::Estimate, estimate);
        loadShader(fxshader::Coarse, coarseFlow);
        loadShader(fxshader::Fine, refine);
        loadShader(fxshader::Compose, compose);
        loadShader(fxshader::Flow, composeFlow);
        loadShader(fxshader::Gather, gather);
        if (bundle) {
            loadShader(fxshader::DetectCut, detectCut);
#if defined(FX_EMBED_SHADERS) && defined(FX_AUTO_PAN)
            if (bundle == &fxshader::standard) loadShader(fxshader::WideMotion, wideCoarse);
#endif
            cut = Texture(device.Get(), 1, 1, DXGI_FORMAT_R16G16_FLOAT, readWrite);
            loadShader(fxshader::Timed, composeAt);
            loadShader(fxshader::Sparse, sparse);
        }
        constants = buffer(device.Get(), sizeof(Settings), D3D11_BIND_CONSTANT_BUFFER);
        D3D11_SAMPLER_DESC desc{};
        desc.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        desc.AddressU = desc.AddressV = desc.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        desc.MaxLOD = D3D11_FLOAT32_MAX;
        check(device->CreateSamplerState(&desc, &sampler), "Linear sampler");
        if (immediate) return;
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
        check(device->CreateQuery(&q, &disjoint), "Clock frequency");
        q.Query = D3D11_QUERY_TIMESTAMP;
        for (auto& stamp : stamps) check(device->CreateQuery(&q, &stamp), "GPU timestamp");
    }

    void run(ID3D11ComputeShader* shader, const Settings& settings, UINT x, UINT y,
             ID3D11ShaderResourceView* luma, ID3D11ShaderResourceView* flow,
             UINT slot, ID3D11UnorderedAccessView* target, ID3D11ShaderResourceView* indices = nullptr) {
        ctx->UpdateSubresource(constants.Get(), 0, nullptr, &settings, 0, 0);
        ID3D11ShaderResourceView* inputs[]{luma, flow, indices};
        ctx->CSSetShaderResources(2, 3, inputs);
        ctx->CSSetUnorderedAccessViews(slot, 1, &target, nullptr);
        ctx->CSSetShader(shader, nullptr, 0);
        ctx->Dispatch(x, y, 1);
        ID3D11UnorderedAccessView* empty = nullptr;
        ctx->CSSetUnorderedAccessViews(slot, 1, &empty, nullptr);
        ID3D11ShaderResourceView* clear[3]{};
        ctx->CSSetShaderResources(2, 3, clear);
    }

#ifdef FX_LINE_FLOW
    bool useLines(bool pure) const {
        return pure && bundle == &fxshader::standard && color == FX_COLOR_SDR && !useHalf && !pixelArt;
    }

    void correctLines() {
        auto& level = frames->levels.front();
        const Settings settings{level.width, level.height, 0, 0, {}};
        auto* luma = level.luma.srv.Get();
        run(lines->profiles.Get(), settings, 96, 1, luma, nullptr, 0, lines->evidence.uav.Get());
        run(lines->consensus.Get(), settings, 2, 9, nullptr, lines->evidence.srv.Get(), 0, lines->matches.uav.Get());
        run(lines->correct.Get(), settings, (level.width+31)/32, (level.height+31)/32,
            luma, level.flow.srv.Get(), 0, frames->corrected.uav.Get(), lines->matches.srv.Get());
        // Cached composition and all phases reuse the same corrected vectors.
        std::swap(level.flow, frames->corrected);
    }
#endif

#ifdef FX_EMBED_RANKED_FLOW
    bool refineMotion(bool pure) const {
        if (!pure || color != FX_COLOR_SDR || pixelArt || frames->levels.size() < 2) return false;
        return useHalf ? bundle == &fxshader::performance : bundle == &fxshader::standard;
    }

    // Run after estimation of this level and before binding it as the parent
    // of the next level. All output phases share the resulting motion field.
    void refineLevel(size_t index) {
        auto& grids = *frames->grids;
        auto& level = frames->levels[index];
        const UINT w = (level.width+3)/4, h = (level.height+3)/4;
        const Settings grid{w, h, 0, 0, {}};
        auto* motion = level.flow.srv.Get();
        auto* luma = level.luma.srv.Get();
        if (index == 2 && grids.coarse.resource) {
            const auto& parent = frames->levels[3];
            const UINT x = (parent.width+3)/4, y = (parent.height+3)/4;
            // One thread group per parent cell. Only the proposal scorer uses
            // this extra search, leaving the original parent field intact.
            run(refinement->search.Get(), {x, y, 0, 0, {}}, x, y,
                parent.luma.srv.Get(), parent.flow.srv.Get(), 0, grids.coarse.uav.Get());
            run(refinement->rank.Get(), grid, (w+7)/8, (h+7)/8,
                motion, luma, 0, grids.ranked.uav.Get(), grids.coarse.srv.Get());
            run(refinement->confidence.Get(), grid, (w+7)/8, (h+7)/8,
                motion, luma, 0, grids.checked.uav.Get(), grids.ranked.srv.Get());
            std::swap(level.flow, grids.checked);
        } else if (index == 1) {
            run(refinement->smooth.Get(), grid, (w+7)/8, (h+7)/8,
                motion, luma, 0, grids.smoothed.uav.Get());
            std::swap(level.flow, grids.smoothed);
        }
    }
#endif

    void resize(UINT w, UINT h, bool pure) {
        if (std::min(w,h) < 32 || std::max(w,h) > 16384)
            throw std::invalid_argument("Invalid image dimensions");
        if (!frames || frames->levels[0].width != w || frames->levels[0].height != h)
            frames = std::make_unique<Frames>(device.Get(), w, h, !immediate, lumaMode, useHalf && pure,
                                              compactLuma != nullptr);
        else if (frames->mode != lumaMode)
            frames->updateLuma(device.Get(), lumaMode);
        auto& full = frames->levels.front();
        if (!firstLevel(pure) && !full.flow.resource)
            full = Level(device.Get(), w, h, Frames::lumaFormat(lumaMode, 0));
#ifdef FX_EMBED_RANKED_FLOW
        if (refineMotion(pure) && !frames->grids) {
            if (!refinement) refinement = std::make_unique<FlowRefinement>(device.Get(), !useHalf);
            frames->grids = std::make_unique<RefinementGrids>(device.Get(), frames->levels, !useHalf);
        }
#endif
#ifdef FX_LINE_FLOW
        if (useLines(pure) && !frames->corrected.resource) {
            if (!lines) lines = std::make_unique<LineFlow>(device.Get());
            frames->corrected = Texture(device.Get(), (w+3)/4, (h+3)/4, LineFlow::format, readWrite);
        }
#endif
    }

    void prepare(const uint8_t* a, const uint8_t* b, bool timed,
                 bool flowOnly, bool advance = false, bool training = false) {
        if (immediate || (!a && !advance) || !b) throw std::invalid_argument("CPU images require fxCreate and valid inputs");
        auto& io = *frames->transfers;
        const UINT w = frames->levels.front().width;
        io.hasPrevious = false;
        if (advance) std::swap(io.a, io.b);
        else ctx->UpdateSubresource(io.a.resource.Get(), 0, nullptr, a, w * 4, 0);
        ctx->UpdateSubresource(io.b.resource.Get(), 0, nullptr, b, w * 4, 0);
        if (timed) {
            ctx->Begin(disjoint.Get());
            ctx->End(stamps[0].Get());
        }
        estimateFlow(io.a.srv.Get(), io.b.srv.Get(), flowOnly, training);
        if (timed) ctx->End(stamps[1].Get());
    }

    // Select the same motion grid for estimation and every output phase.
    size_t firstLevel(bool pure) const {
        return useHalf && pure && frames->levels.size() > 1 ? 1 : 0;
    }

    void prepareCompactLuma(size_t first) {
        const auto& full = frames->levels[0];
        const auto& fine = frames->levels[first];
        const auto& mid = frames->levels[first + 1];
        ID3D11UnorderedAccessView* extra[]{mid.luma.uav.Get(), frames->halfSource.uav.Get()};
        ctx->CSSetUnorderedAccessViews(1, 2, extra, nullptr);
        run(compactLuma.Get(), {fine.width, fine.height, full.width, full.height},
            (mid.width + 7) / 8, (mid.height + 7) / 8, nullptr, nullptr, 0, fine.luma.uav.Get());
        ID3D11UnorderedAccessView* clear[2]{};
        ctx->CSSetUnorderedAccessViews(1, 2, clear, nullptr);
    }

    void bindPair(ID3D11ShaderResourceView* const* images) {
        ctx->CSSetConstantBuffers(0, 1, constants.GetAddressOf());
        ctx->CSSetSamplers(0, 1, sampler.GetAddressOf());
        ctx->CSSetShaderResources(0, 2, images);
    }

    void estimateFlow(ID3D11ShaderResourceView* a, ID3D11ShaderResourceView* b, bool flowOnly,
                      bool training = false) {
        ID3D11ShaderResourceView* images[]{a, b};
        bindPair(images);
        ID3D11ShaderResourceView* previous = nullptr;
        const size_t first = firstLevel(flowOnly);
        const auto& full = frames->levels.front();
        size_t start = first;
        if (frames->halfSource.resource) {
            prepareCompactLuma(first);
            previous = frames->halfSource.srv.Get();
            start = first + 2;
        }
        for (size_t i = start; i < frames->levels.size(); ++i) {
            auto& level = frames->levels[i];
            Settings settings{level.width, level.height, 0, 0, {}};
            auto* shader = previous ? shrink.Get() : luminance.Get();
            if (first && !previous) {
                shader = halfLuma.Get();
                settings.coarsest = full.width;
                settings.passValue = full.height;
            }
            settings.weights[123] = float(color);
            run(shader, settings, (level.width+7)/8,
                (level.height+7)/8, previous, nullptr, 0, level.luma.uav.Get());
            previous = level.luma.srv.Get();
        }
        if (detectCut) {
            // Gather must see the unmodified motion features for training.
            Settings settings{full.width, full.height, 0, training ? 1u : 0u, {}};
            settings.weights[123] = float(color);
            run(detectCut.Get(), settings, 1, 1, previous, nullptr, 0, cut.uav.Get());
            ctx->CSSetShaderResources(0, 1, cut.srv.GetAddressOf());
        }
        ID3D11ShaderResourceView* coarse = nullptr;
#ifdef FX_GATE_TEXTURE
        ID3D11ShaderResourceView* previousAlt = nullptr;
#endif
        for (auto it = frames->levels.rbegin(); it != frames->levels.rend() - first; ++it) {
            Settings settings{it->width, it->height, coarse ? 0u : 1u, 0, {}};
            // Only the full-resolution pass uses the local 9-tap refinement.
            bool large = std::max(it->width, it->height) > 400;
            bool fine = &*it == &frames->levels.front() && coarse && large;
#ifdef FX_GATE_TEXTURE
            ctx->CSSetShaderResources(5, 1, &previousAlt);
            ctx->CSSetUnorderedAccessViews(4, 1, it->alternative.uav.GetAddressOf(), nullptr);
#endif
            auto* shader = fine ? refine.Get() : estimate.Get();
            if (bundle && coarse && large && !fine) {
                const bool last = first && &*it == &frames->levels[first];
                shader = last && halfRefine ? halfRefine.Get() : sparse.Get();
            }
            const bool firstFlow = !coarse && flowOnly;
            if (firstFlow) {
                bool wide = panMode == PanMode::Wide;
#if defined(FX_EMBED_SHADERS) && defined(FX_AUTO_PAN)
                // The tested horizontal range assumes a 32-pixel coarse step.
                if (panMode == PanMode::Automatic)
                    wide = bundle == &fxshader::standard && !useHalf && frames->levels.size() == 6;
#endif
                shader = wide ? wideCoarse.Get() : coarseFlow.Get();
            }
            // The embedded paired search uses 4x4 threads. Each thread covers 4x4 pixels.
            const UINT tile = firstFlow && bundle ? 16 : 32;
            run(shader, settings, (it->width+tile-1)/tile, (it->height+tile-1)/tile,
                it->luma.srv.Get(), coarse, 1, it->flow.uav.Get());
#ifdef FX_GATE_TEXTURE
            ID3D11UnorderedAccessView* empty = nullptr;
            ctx->CSSetUnorderedAccessViews(4, 1, &empty, nullptr);
            previousAlt = nullptr;
            ctx->CSSetShaderResources(5, 1, &previousAlt);
            previousAlt = it->alternative.srv.Get();
#endif
#ifdef FX_EMBED_RANKED_FLOW
            if (!training && refineMotion(flowOnly))
                refineLevel(static_cast<size_t>(&*it - frames->levels.data()));
#endif
            coarse = it->flow.srv.Get();
        }
        if (detectCut) ctx->CSSetShaderResources(0, 1, images);
#ifdef FX_LINE_FLOW
        if (useLines(flowOnly) && !training) correctLines();
#endif
    }

    void fuse(Settings settings, UINT multiplier, ID3D11UnorderedAccessView* const* outputs,
              bool packed = false, const float* times = nullptr) {
        settings.weights[123] = float(color);
        const size_t first = firstLevel(settings.passValue != 0);
        for (UINT i = 1; i < multiplier; ++i) {
            if (!outputs[i-1]) continue;
            // Pair first with last, even when the requested times are asymmetric.
            const UINT other = multiplier - i;
            const bool mirror = bundle && i != other && outputs[other-1];
            if (mirror && i > other) continue;
            auto* shader = settings.passValue ? composeFlow.Get() : compose.Get();
            if (2 * i != multiplier) {
                shader = bundle && !mirror ? singleTime.Get() : composeAt.Get();
                settings.weights[121] = float(i) / multiplier;
                settings.weights[122] = float(multiplier - i) / multiplier;
            }
            if (packed) shader = mirror ? packRgbPair.Get() : packRgb.Get();
            if (first) {
                if (packed) shader = mirror ? halfRgbPair.Get() : halfRgb.Get();
                else if (mirror) shader = halfPair.Get();
                else shader = 2 * i == multiplier ? halfFlow.Get() : halfSingleTime.Get();
            }
            const UINT gx = mirror ? 16 : 8, gy = mirror ? 4 : 8;
            if (mirror) {
                // Only pure flow supports multiple outputs. The model slots
                // are unused, so store the mirrored phase in the same buffer.
                settings.weights[0] = settings.weights[122];
                settings.weights[1] = settings.weights[121];
                ctx->CSSetUnorderedAccessViews(4, 1, &outputs[other-1], nullptr);
            }
            if (times) {
                shader = mirror ? phasePair[first].Get() : phaseSingle[first].Get();
                fxphase::set(settings.weights, times, i-1, other-1);
            }
            run(shader, settings, (settings.width+gx-1)/gx, (settings.height+gy-1)/gy,
                nullptr, frames->levels[first].flow.srv.Get(), 2, outputs[i-1]);
            if (mirror) {
                ID3D11UnorderedAccessView* empty = nullptr;
                ctx->CSSetUnorderedAccessViews(4, 1, &empty, nullptr);
            }
        }
        if (pixelArt && settings.passValue) {
            // The post-pass reads only A/B and the existing luminance pyramid.
            // Bind a disjoint set of output UAVs for the whole batch.
            const size_t level = std::min<size_t>(3, frames->levels.size() - 1);
            Settings art{settings.width, settings.height, 1u << level,
                         multiplier | (packed ? 8u : 0u), {}};
            for (UINT i = 0; i < multiplier - 1; ++i)
                if (!outputs[i]) art.passValue |= 1u << (4 + i);
            if (multiplier > 2)
                ctx->CSSetUnorderedAccessViews(4, multiplier - 2, outputs + 1, nullptr);
            run(sprite.Get(), art, (art.width + 127)/128, (art.height + 127)/128,
                frames->levels[level].luma.srv.Get(), cut.srv.Get(), 2, outputs[0]);
            if (multiplier > 2) {
                ID3D11UnorderedAccessView* empty[FX_MAX_OUTPUTS-1]{};
                ctx->CSSetUnorderedAccessViews(4, multiplier - 2, empty, nullptr);
            }
        }
        unbindImages();
    }

    void unbindImages() {
        ID3D11ShaderResourceView* empty[2]{};
        ctx->CSSetShaderResources(0, 2, empty);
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

FxContext* fxCreateD3D11(const wchar_t* shader, ID3D11Device* device) {
    return fxCreateD3D11Ex(shader, device, FX_COLOR_SDR);
}

FxContext* fxCreateD3D11Ex(const wchar_t* shader, ID3D11Device* device, UINT color) {
    try {
        return new FxContext(shader, device, color);
    } catch (const std::exception& error) {
        lastError = error.what();
        return nullptr;
    }
}

int fxSetHalfFlow(FxContext* context, int enabled) {
    try {
        if (!context || (enabled != 0 && enabled != 1))
            throw std::invalid_argument("Expected a context and a half-flow flag of 0 or 1");
        if (enabled && !context->bundle)
            throw std::invalid_argument("Half flow requires embedded shaders");
#ifdef FX_EMBED_SHADERS
        if (enabled && !context->halfLuma) {
            if (context->bundle == &fxshader::standard)
                context->loadShader(fxshader::HalfRefine, context->halfRefine);
            context->loadShader(fxshader::HalfFlow, context->halfFlow);
            context->loadShader(fxshader::HalfPair, context->halfPair);
            context->loadShader(fxshader::HalfRgb, context->halfRgb);
            context->loadShader(fxshader::HalfRgbPair, context->halfRgbPair);
            context->loadShader(fxshader::HalfLuma, context->halfLuma);
        }
#endif
        if (enabled && !context->useHalf && context->frames && context->frames->levels.size() > 1) {
            auto& full = context->frames->levels.front();
            full = Level(full.width, full.height);
        }
        context->useHalf = enabled != 0;
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxSetWideMotion(FxContext* context, int enabled) {
    try {
        if (!context || (enabled != 0 && enabled != 1))
            throw std::invalid_argument("Expected a context and a wide-motion flag of 0 or 1");
        if (enabled && !context->bundle)
            throw std::invalid_argument("Wide motion requires embedded shaders");
        if (enabled && !context->wideCoarse)
            context->loadShader(fxshader::WideMotion, context->wideCoarse);
        context->panMode = enabled ? FxContext::PanMode::Wide : FxContext::PanMode::Local;
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxSetPixelArt(FxContext* context, int enabled) {
    try {
        if (!context || (enabled != 0 && enabled != 1))
            throw std::invalid_argument("Expected a context and a pixel-art flag of 0 or 1");
        if (enabled && !context->bundle)
            throw std::invalid_argument("Pixel-art mode requires embedded shaders");
        if (enabled && context->color)
            throw std::invalid_argument("Pixel-art mode requires SDR");
        if (enabled && !context->sprite) context->loadShader(fxshader::PixelArt, context->sprite);
        context->pixelArt = enabled != 0;
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

void fx11::prepare(FxContext* gpu, UINT width, UINT height, bool pure) {
    gpu->resize(width, height, pure);
    if (!pure) return;
    const auto half = gpu->firstLevel(true);
    auto& single = half ? gpu->halfSingleTime : gpu->singleTime;
    if (!single) gpu->loadShader(half ? fxshader::HalfSingleTime : fxshader::SingleTime, single);
    if (!gpu->phaseSingle[half])
        gpu->loadShader(half ? fxshader::HalfPhaseSingle : fxshader::PhaseSingle, gpu->phaseSingle[half]);
    if (!gpu->phasePair[half])
        gpu->loadShader(half ? fxshader::HalfPhasePair : fxshader::PhasePair, gpu->phasePair[half]);
}

ID3D11Texture2D* fx11::sceneCut(FxContext* gpu) { return gpu->cut.resource.Get(); }

bool fx11::supportsCompactLuma(ID3D11Device* device) {
    constexpr UINT required = FX_SDR_INPUT | FX_SDR_OUTPUT;
    return (queryUsage(device, DXGI_FORMAT_R8G8_UNORM) & required) == required;
}

bool fx11::enableCompactLuma(FxContext* context) {
    // Historical probes also compile this file with older shader bundles.
#ifdef FX_EMBED_BALANCED
    auto* device = context->device.Get();
    if (!supportsCompactLuma(device)) return false;
    if (context->useHalf) {
#ifdef FX_EMBED_COMPACT_HALF
        return SUCCEEDED(device->CreateComputeShader(fxshader::compactHalfLuma, sizeof(fxshader::compactHalfLuma),
                                                      nullptr, &context->compactLuma));
#else
        return false;
#endif
    }
    return SUCCEEDED(device->CreateComputeShader(fxshader::balancedLuma, sizeof(fxshader::balancedLuma),
                                                  nullptr, &context->compactLuma));
#else
    return false;
#endif
}

int fxSetLuma8(FxContext* context, int enabled) {
    if (enabled != 0 && enabled != 1) {
        lastError = "Expected a luma8 flag of 0 or 1";
        return -1;
    }
    return fxSetLumaMode(context, enabled ? FX_LUMA_UNORM8 : FX_LUMA_FLOAT16);
}

int fxSetLumaMode(FxContext* context, int mode) {
    try {
        if (!context || (mode != FX_LUMA_FLOAT16 && mode != FX_LUMA_UNORM8 && mode != FX_LUMA_MIXED))
            throw std::invalid_argument("Expected a context and a valid luminance mode");
        if (mode == context->lumaMode) return 0;
        if (mode != FX_LUMA_FLOAT16) {
            UINT support = 0;
            check(context->device->CheckFormatSupport(DXGI_FORMAT_R8G8_UNORM, &support), "Check R8G8_UNORM");
            constexpr UINT required = D3D11_FORMAT_SUPPORT_TEXTURE2D | D3D11_FORMAT_SUPPORT_SHADER_SAMPLE |
                                      D3D11_FORMAT_SUPPORT_TYPED_UNORDERED_ACCESS_VIEW;
            if ((support & required) != required)
                throw std::runtime_error("R8G8_UNORM sampling or UAV writes unsupported. Use default precision");
        }
        context->lumaMode = mode;
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxQueryFormatD3D11(FxContext* context, UINT format, UINT* flags) {
    if (flags) *flags = 0;
    if (!context || !context->immediate || !flags) {
        lastError = "Expected an fxCreateD3D11 context and format flags pointer";
        return -1;
    }
    *flags = context->usage(format);
    return 0;
}

int fx11::submitBatch(FxContext* context, ID3D11ShaderResourceView* a, ID3D11ShaderResourceView* b,
                       const float* weights, UINT multiplier, ID3D11UnorderedAccessView* const* outputs,
                       UINT count, bool allowOmissions, bool validateOnly, Queries* timing, const float* times,
                       fxphase::Stage stage) {
    try {
        if (!context || !context->immediate || !a || !b || !outputs)
            throw std::invalid_argument("Expected fxCreateD3D11 and valid views");
        if (multiplier < 2 || multiplier > FX_MAX_FLOW_MULTIPLIER || count != multiplier - 1)
            throw std::invalid_argument("Expected 2x to 6x and exactly multiplier-1 outputs");
        auto& gpu = *context;
        if (gpu.color && weights) throw std::invalid_argument("HDR requires pure flow");
        std::array<ComPtr<ID3D11Texture2D>, FX_MAX_OUTPUTS> targets;
        D3D11_TEXTURE2D_DESC size{};
        for (UINT i = 0; i < count; ++i) {
            if (!outputs[i] && allowOmissions) continue;
            if (!outputs[i]) throw std::invalid_argument("Missing output UAV");
            D3D11_UNORDERED_ACCESS_VIEW_DESC dst{};
            outputs[i]->GetDesc(&dst);
            if (dst.ViewDimension != D3D11_UAV_DIMENSION_TEXTURE2D || dst.Texture2D.MipSlice ||
                !(gpu.usage(dst.Format) & FX_SDR_OUTPUT))
                throw std::invalid_argument("Expected a mip-0 RGBA8, RGB10A2, RGBA16 UNORM or RGBA16F UAV");
            targets[i] = textureOf(outputs[i], gpu.device.Get());
            D3D11_TEXTURE2D_DESC desc{};
            targets[i]->GetDesc(&desc);
            if (size.Width && (desc.Width != size.Width || desc.Height != size.Height))
                throw std::invalid_argument("Output sizes differ");
            size = desc;
            for (UINT j = 0; j < i; ++j)
                if (targets[i].Get() == targets[j].Get())
                    throw std::invalid_argument("Output textures must be distinct");
        }
        if (stage == fxphase::Stage::Estimate)
            textureOf(b, gpu.device.Get())->GetDesc(&size);
        else if (!size.Width) throw std::invalid_argument("Request at least one output");
        for (auto* view : {a, b}) {
            D3D11_SHADER_RESOURCE_VIEW_DESC src{};
            view->GetDesc(&src);
            if (src.ViewDimension != D3D11_SRV_DIMENSION_TEXTURE2D || src.Texture2D.MostDetailedMip ||
                !(gpu.usage(src.Format) & FX_SDR_INPUT))
                throw std::invalid_argument("Expected mip-0 RGBA8/BGRA8, RGB10A2, RGBA16 UNORM or RGBA16F SRVs");
            auto texture = textureOf(view, gpu.device.Get());
            D3D11_TEXTURE2D_DESC source{};
            texture->GetDesc(&source);
            for (UINT i = 0; i < count; ++i)
                if (texture.Get() == targets[i].Get())
                    throw std::invalid_argument("Output aliases input");
            if (source.Width != size.Width || source.Height != size.Height)
                throw std::invalid_argument("Output must be separate and match both input dimensions");
        }
        const auto settings = fusionSettings(size.Width, size.Height, weights);
        if (validateOnly) return 0;
        bool offCentre = false, needSingle = false;
        for (UINT i = 1; 2*i < multiplier; ++i) {
            const bool left = outputs[i-1], right = outputs[multiplier-i-1];
            offCentre |= left || right;
            needSingle |= left != right;
        }
        if (offCentre) gpu.ensureBatch(multiplier);
        gpu.resize(size.Width, size.Height, weights == nullptr);
        if (times) {
            const auto half = gpu.firstLevel(true);
            if (count > 1 && !gpu.phasePair[half])
                gpu.loadShader(half ? fxshader::HalfPhasePair : fxshader::PhasePair, gpu.phasePair[half]);
            if ((count & 1) && !gpu.phaseSingle[half])
                gpu.loadShader(half ? fxshader::HalfPhaseSingle : fxshader::PhaseSingle, gpu.phaseSingle[half]);
        } else if (gpu.bundle && needSingle) {
            if (gpu.firstLevel(true)) {
                if (!gpu.halfSingleTime) gpu.loadShader(fxshader::HalfSingleTime, gpu.halfSingleTime);
            } else if (!gpu.singleTime) gpu.loadShader(fxshader::SingleTime, gpu.singleTime);
        }
        // A single-threaded device cannot create deferred contexts. Isolate all
        // pipeline stages (including conflicting host SRV/UAV bindings) instead.
        struct StateScope {
            ID3D11DeviceContext1* ctx;
            ComPtr<ID3DDeviceContextState> saved;
            ~StateScope() {
                if (ctx) {
                    ctx->ClearState();
                    ctx->SwapDeviceContextState(saved.Get(), nullptr);
                }
            }
        } state{gpu.single.Get(), {}};
        if (state.ctx) state.ctx->SwapDeviceContextState(gpu.isolated.Get(), &state.saved);
        if (timing) {
            gpu.ctx->Begin(timing->disjoint.Get());
            gpu.ctx->End(timing->start.Get());
        }
        if (stage == fxphase::Stage::Compose) {
            ID3D11ShaderResourceView* pair[]{a, b};
            gpu.bindPair(pair);
        } else {
            gpu.estimateFlow(a, b, weights == nullptr);
        }
        if (timing) gpu.ctx->End(timing->flowEnd.Get());
        if (stage == fxphase::Stage::Estimate) gpu.unbindImages();
        else gpu.fuse(settings, multiplier, outputs, false, times);
        if (timing) {
            gpu.ctx->End(timing->end.Get());
            gpu.ctx->End(timing->disjoint.Get());
        }
        if (!state.ctx) {
            ComPtr<ID3D11CommandList> commands;
            check(gpu.ctx->FinishCommandList(FALSE, &commands), "Record midpoint commands");
            gpu.immediate->ExecuteCommandList(commands.Get(), TRUE);
        }
        check(gpu.device->GetDeviceRemovedReason(), "Submit midpoint commands");
        return 0;
    } catch (const std::invalid_argument& error) {
        lastError = error.what();
        return invalidBatch;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxMidpointD3D11(FxContext* context, ID3D11ShaderResourceView* a, ID3D11ShaderResourceView* b,
                    const float* weights, ID3D11UnorderedAccessView* output) {
    return fx11::submitBatch(context, a, b, weights, 2, &output, 1) ? -1 : 0;
}

int fxInterpolateD3D11(FxContext* context, ID3D11ShaderResourceView* a, ID3D11ShaderResourceView* b,
                       UINT multiplier, ID3D11UnorderedAccessView* const* outputs, UINT count) {
    return fx11::submitBatch(context, a, b, nullptr, multiplier, outputs, count) ? -1 : 0;
}

int fxInterpolateSelectedD3D11(FxContext* context, ID3D11ShaderResourceView* a, ID3D11ShaderResourceView* b,
                               UINT multiplier, ID3D11UnorderedAccessView* const* outputs, UINT count) {
    return fx11::submitBatch(context, a, b, nullptr, multiplier, outputs, count, true) ? -1 : 0;
}

int fxUsesEmbeddedShaders(FxContext* context) { return context && context->bundle ? 1 : 0; }
const wchar_t* fxAdapter(FxContext* context) { return context ? context->name.c_str() : L""; }
const char* fxLastError() { return lastError.c_str(); }
void fxDestroy(FxContext* context) { delete context; }

// Large readbacks have no temporal locality during the transfer. Avoid
// allocating cache lines for the destination on x64. Write only full rows
// with aligned stores and finish before exposing the results to callers.
static void copyFrame(const D3D11_MAPPED_SUBRESOURCE& src, uint8_t* dst, UINT h, size_t bytes) {
    auto* input = static_cast<const uint8_t*>(src.pData);
#if defined(_M_X64) || defined(__x86_64__)
    if (bytes * h >= 4 * 1024 * 1024 && !(reinterpret_cast<uintptr_t>(dst) & 15) && !(bytes & 15)) {
        for (UINT y = 0; y < h; ++y) {
            const auto* row = input + size_t(y) * src.RowPitch;
            for (size_t x = 0; x < bytes; x += 16) {
                auto pixels = _mm_loadu_si128(reinterpret_cast<const __m128i*>(row + x));
                _mm_stream_si128(reinterpret_cast<__m128i*>(dst + x), pixels);
            }
            dst += bytes;
        }
        _mm_sfence();
        return;
    }
#endif
    for (UINT y = 0; y < h; ++y)
        std::memcpy(dst + size_t(y)*bytes, input + size_t(y)*src.RowPitch, bytes);
}

static int interpolateBatch(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
                            const float* weights, UINT multiplier, uint8_t* result, size_t capacity,
                            FxTiming* timing, bool rgb = false, bool advance = false) {
    try {
        if (!context || context->immediate || (!advance && !a) || !b || !result)
            throw std::invalid_argument("Expected fxCreate and valid image buffers");
        if (multiplier < 2 || multiplier > FX_MAX_FLOW_MULTIPLIER || std::min(w,h) < 32 || std::max(w,h) > 16384)
            throw std::invalid_argument("Expected 2x to 6x and dimensions from 32 to 16384");
        const size_t rowBytes = size_t(w) * (rgb ? 3 : 4);
        const size_t stride = rowBytes * h;
        if (capacity < stride * (multiplier - 1))
            throw std::invalid_argument("Output buffer is too small for this multiplier");
        auto& gpu = *context;
        if (advance && (!gpu.frames || !gpu.frames->transfers->hasPrevious ||
                        gpu.frames->levels.front().width != w || gpu.frames->levels.front().height != h))
            throw std::invalid_argument("Seed the sequence with a full pure-flow pair of this size");
        const auto settings = fusionSettings(w, h, weights);
        gpu.ensureBatch(multiplier);
        gpu.resize(w, h, weights == nullptr);
        auto& io = *gpu.frames->transfers;
        const bool packed = rgb && gpu.bundle;
        if (packed && !gpu.firstLevel(true)) {
            if (multiplier % 2 == 0 && !gpu.packRgb) gpu.loadShader(fxshader::Rgb, gpu.packRgb);
            if (multiplier != 2 && !gpu.packRgbPair) gpu.loadShader(fxshader::RgbPair, gpu.packRgbPair);
        }
        io.ensureOutputs(gpu.device.Get(), packed ? (3*w+3)/4 : w, h, multiplier-1);
        ID3D11UnorderedAccessView* outputs[FX_MAX_OUTPUTS]{};
        for (UINT i = 0; i < multiplier - 1; ++i)
            outputs[i] = io.outputs[i].image.uav.Get();
        gpu.prepare(a, b, timing != nullptr, weights == nullptr, advance);
        gpu.fuse(settings, multiplier, outputs, packed);
        if (timing) {
            gpu.ctx->End(gpu.stamps[2].Get());
            gpu.ctx->End(gpu.disjoint.Get());
        }
        // Queue all copies before the first blocking Map so CPU and GPU transfers overlap.
        for (UINT i = 0; i < multiplier - 1; ++i) {
            auto& output = io.outputs[i];
            gpu.ctx->CopyResource(output.staging.resource.Get(), output.image.resource.Get());
        }
        for (UINT i = 0; i < multiplier - 1; ++i) {
            Readback data(gpu.ctx.Get(), io.outputs[i].staging.resource.Get());
            auto* frame = result + i * stride;
            if (!rgb || packed) {
                copyFrame(data.mapped, frame, h, rowBytes);
                continue;
            }
            for (UINT y = 0; y < h; ++y) {
                const auto* row = static_cast<const uint8_t*>(data.mapped.pData) + size_t(y) * data.mapped.RowPitch;
                auto* dst = frame + size_t(y) * rowBytes;
                for (UINT x = 0; x < w; ++x) std::memcpy(dst + x * 3, row + x * 4, 3);
            }
        }
        if (timing) gpu.readTiming(*timing);
        io.hasPrevious = weights == nullptr;
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}

int fxMidpoint(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
               const float* weights, uint8_t* result, FxTiming* timing) {
    return interpolateBatch(context, w, h, a, b, weights, 2, result, size_t(w) * h * 4, timing);
}

int fxInterpolate(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
                  UINT multiplier, uint8_t* results, size_t capacity, FxTiming* timing) {
    return interpolateBatch(context, w, h, a, b, nullptr, multiplier, results, capacity, timing);
}

int fxInterpolateRGB(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
                     UINT multiplier, uint8_t* results, size_t capacity, FxTiming* timing) {
    return interpolateBatch(context, w, h, a, b, nullptr, multiplier, results, capacity, timing, true);
}

int fxInterpolateNext(FxContext* context, UINT w, UINT h, const uint8_t* b,
                      UINT multiplier, uint8_t* results, size_t capacity, FxTiming* timing) {
    return interpolateBatch(context, w, h, nullptr, b, nullptr, multiplier, results, capacity, timing, false, true);
}

int fxInterpolateNextRGB(FxContext* context, UINT w, UINT h, const uint8_t* b,
                         UINT multiplier, uint8_t* results, size_t capacity, FxTiming* timing) {
    return interpolateBatch(context, w, h, nullptr, b, nullptr, multiplier, results, capacity, timing, true, true);
}

#ifdef FX_FLOW_READBACK
// Only in the offline probe DLL. Read the grid from the most recent pure-flow
// batch, without recomputing motion through the model's sample extraction path.
extern "C" FX_API int fxReadFlowGrid(FxContext* context, UINT level, UINT w, UINT h,
                                    uint8_t* dst, size_t capacity) {
    try {
        if (!context || context->immediate || !context->frames || !context->frames->transfers ||
            !context->frames->transfers->hasPrevious || level >= context->frames->levels.size())
            throw std::invalid_argument("Expected a completed flow batch and a valid level");
        auto& grid = context->frames->levels[level];
        if (!dst || !grid.flow.resource || level < context->firstLevel(true) ||
            w != (grid.width+3)/4 || h != (grid.height+3)/4 || capacity < size_t(w)*h*8)
            throw std::invalid_argument("Invalid flow grid or FP16 buffer");
        Texture staging(context->device.Get(), w, h, DXGI_FORMAT_R16G16B16A16_FLOAT, 0);
        context->ctx->CopyResource(staging.resource.Get(), grid.flow.resource.Get());
        Readback data(context->ctx.Get(), staging.resource.Get());
        copyFrame(data.mapped, dst, h, size_t(w)*8);
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}
#endif

int fxSamples(FxContext* context, UINT w, UINT h, const uint8_t* a, const uint8_t* b,
              const uint32_t* indices, UINT count, float* records) {
    try {
        if (!context || context->immediate || !records || !indices || count == 0 || count > 65536)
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
        gpu.resize(w, h, false);
        gpu.prepare(a, b, false, false, false, true);
        Settings settings{w, h, 0, count, {}};
#ifdef FX_GATE_TEXTURE
        auto extra = gpu.frames->levels.front().alternative.srv.Get();
        gpu.ctx->CSSetShaderResources(5, 1, &extra);
#endif
        gpu.run(gpu.gather.Get(), settings, (count+63)/64, 1, nullptr,
                gpu.frames->levels.front().flow.srv.Get(), 3, uav.Get(), srv.Get());
#ifdef FX_GATE_TEXTURE
        extra = nullptr;
        gpu.ctx->CSSetShaderResources(5, 1, &extra);
#endif
        gpu.unbindImages();
        gpu.ctx->CopyResource(staging.Get(), output.Get());
        Readback data(gpu.ctx.Get(), staging.Get());
        std::memcpy(records, data.mapped.pData, count * stride);
        return 0;
    } catch (const std::exception& error) {
        lastError = error.what();
        return -1;
    }
}
