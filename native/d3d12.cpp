#include "scratch.h"
#include "dispatch_graph.h"
#include "frayxel_rt_d3d12.h"
#include "realtime_native.h"
#include "dxil.h"
#include <memory>
#include <map>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>

using namespace sdr;
using Microsoft::WRL::ComPtr;
using Resource = ComPtr<ID3D12Resource>;

// Explicit typed views are constrained to the supported resource family.
static bool matchesView(DXGI_FORMAT resource, DXGI_FORMAT view) {
    if (resource == view) return true;
    switch (resource) {
    case DXGI_FORMAT_R8G8B8A8_TYPELESS: return view == DXGI_FORMAT_R8G8B8A8_UNORM;
    case DXGI_FORMAT_B8G8R8A8_TYPELESS: return view == DXGI_FORMAT_B8G8R8A8_UNORM;
    case DXGI_FORMAT_R10G10B10A2_TYPELESS: return view == DXGI_FORMAT_R10G10B10A2_UNORM;
    case DXGI_FORMAT_R16G16B16A16_TYPELESS:
        return view == DXGI_FORMAT_R16G16B16A16_UNORM || view == DXGI_FORMAT_R16G16B16A16_FLOAT;
    default: return false;
    }
}

static void check(HRESULT hr) {
    if (hr == DXGI_ERROR_DEVICE_REMOVED || hr == DXGI_ERROR_DEVICE_RESET)
        throw rt::DeviceLost("D3D12 device lost, HRESULT=" + std::to_string(hr));
    if (FAILED(hr)) throw std::runtime_error("D3D12 failure " + std::to_string(hr));
}

static void transition(ID3D12GraphicsCommandList *cmd, ID3D12Resource *texture, D3D12_RESOURCE_STATES before,
                       D3D12_RESOURCE_STATES after) {
    D3D12_RESOURCE_BARRIER b{};
    b.Transition = {texture, 0, before, after};
    cmd->ResourceBarrier(1, &b);
}

struct Pipelines {
    ComPtr<ID3D12RootSignature> root;
    std::map<std::string, ComPtr<ID3D12PipelineState>> cache;
    explicit Pipelines(ID3D12Device *d) {
        D3D12_DESCRIPTOR_RANGE ranges[]{{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 4, 0, 0, 0},
                                        {D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 3, 0, 0, 4},
                                        {D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 1, 4, 0, 7}};
        D3D12_ROOT_PARAMETER params[2]{};
        params[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
        params[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        params[1].DescriptorTable = {3, ranges};
        D3D12_STATIC_SAMPLER_DESC sampler{};
        sampler.Filter = D3D12_FILTER_MIN_MAG_MIP_LINEAR;
        sampler.AddressU = sampler.AddressV = sampler.AddressW = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.MaxLOD = D3D12_FLOAT32_MAX;
        sampler.MaxAnisotropy = 1;
        sampler.ComparisonFunc = D3D12_COMPARISON_FUNC_ALWAYS;
        D3D12_ROOT_SIGNATURE_DESC desc{2, params, 1, &sampler};
        ComPtr<ID3DBlob> blob;
        check(D3D12SerializeRootSignature(&desc, D3D_ROOT_SIGNATURE_VERSION_1, &blob, nullptr));
        check(d->CreateRootSignature(0, blob->GetBufferPointer(), blob->GetBufferSize(), IID_PPV_ARGS(&root)));
    }
    ID3D12PipelineState *get(ID3D12Device *d, const Pass &pass) {
        auto it = cache.find(pass.name);
        if (it != cache.end()) return it->second.Get();
        auto code = kernel(pass.name);
        D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};
        ps.pRootSignature = root.Get();
        ps.CS = {code.data, code.size};
        ComPtr<ID3D12PipelineState> pipeline;
        check(d->CreateComputePipelineState(&ps, IID_PPV_ARGS(&pipeline)));
        cache.emplace(pass.name, pipeline);
        return pipeline.Get();
    }
};

struct Dispatch {
    ID3D12RootSignature *root;
    ComPtr<ID3D12DescriptorHeap> heap;
    Resource constants;
    std::vector<ID3D12PipelineState *> shaders;
    PhasePipelines<ID3D12PipelineState *> phases;
    U stride;

    Dispatch(ID3D12Device *d, const Graph &p, Pipelines &shared) : root(shared.root.Get()) {
        D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, U(p.passes.size()) * 8,
                                      D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
        check(d->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&heap)));
        stride = d->GetDescriptorHandleIncrementSize(hd.Type);
        constants = buffer(d, p.passes.size() * sizeof(Settings), false);
        void *data;
        check(constants->Map(0, nullptr, &data));
        for (size_t i = 0; i < p.passes.size(); ++i)
            std::memcpy(static_cast<uint8_t *>(data) + i * sizeof(Settings), &p.passes[i].data, sizeof(Settings));
        constants->Unmap(0, nullptr);
        for (const auto &pass : p.passes)
            shaders.push_back(shared.get(d, pass));
    }

    void bind(ID3D12Device *d, const Graph &p, const std::vector<Resource> &images) {
        auto cpu = heap->GetCPUDescriptorHandleForHeapStart();
        for (const auto &pass : p.passes) {
            for (auto id : pass.inputs) {
                D3D12_SHADER_RESOURCE_VIEW_DESC view{};
                view.Format = dxgiFormats[p.images[id].format];
                view.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
                view.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
                view.Texture2D.MipLevels = 1;
                d->CreateShaderResourceView(images[id].Get(), &view, cpu);
                cpu.ptr += stride;
            }
            for (U i = 0; i < 4; ++i) {
                D3D12_UNORDERED_ACCESS_VIEW_DESC uav{};
                const U id = pass.storage(i);
                uav.Format = dxgiFormats[p.images[id ? id : pass.output].format];
                uav.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
                auto target = id ? images[id].Get() : nullptr;
                d->CreateUnorderedAccessView(target, nullptr, &uav, cpu);
                cpu.ptr += stride;
            }
        }
    }

    static Resource buffer(ID3D12Device *d, size_t size, bool readback) {
        D3D12_HEAP_PROPERTIES heap{readback ? D3D12_HEAP_TYPE_READBACK : D3D12_HEAP_TYPE_UPLOAD};
        D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_BUFFER, 0, size, 1, 1, 1, DXGI_FORMAT_UNKNOWN, {1, 0},
                                 D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
        Resource result;
        check(d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                         readback ? D3D12_RESOURCE_STATE_COPY_DEST
                                                  : D3D12_RESOURCE_STATE_GENERIC_READ,
                                         nullptr, IID_PPV_ARGS(&result)));
        return result;
    }

    // Inputs in NON_PIXEL_SHADER_RESOURCE. Other images start as UAV.
    // Intermediate writes become shader reads. Final outputs stay in UAV.
    void record(ID3D12GraphicsCommandList *cmd, const Graph &p, const std::vector<Resource> &images,
                U rate = 0, U mask = 0, ID3D12QueryHeap *timer = nullptr) {
        bool flow = true;
        if (timer) cmd->EndQuery(timer, D3D12_QUERY_TYPE_TIMESTAMP, 0);
        cmd->SetComputeRootSignature(root);
        cmd->SetDescriptorHeaps(1, heap.GetAddressOf());
        if (p.composeOnly)
            transition(cmd, images[p.motion].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                       D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        auto gpu = heap->GetGPUDescriptorHandleForHeapStart();
        for (size_t i = 0; i < p.passes.size(); ++i) {
            const auto &pass = p.passes[i];
            if (!pass.selected(rate, mask)) {
                gpu.ptr += stride * 8;
                continue;
            }
            if (timer && flow && pass.slot == 2) {
                cmd->EndQuery(timer, D3D12_QUERY_TYPE_TIMESTAMP, 1);
                flow = false;
            }
            cmd->SetPipelineState(phases.select(p, pass, shaders[i]));
            cmd->SetComputeRootConstantBufferView(0, constants->GetGPUVirtualAddress() + i * sizeof(Settings));
            cmd->SetComputeRootDescriptorTable(1, gpu);
            cmd->Dispatch(pass.x, pass.y, 1);
            pass.forScratchWrites([&](U id) {
                transition(cmd, images[id].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                           D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            });
            gpu.ptr += stride * 8;
        }
        if (timer && flow) cmd->EndQuery(timer, D3D12_QUERY_TYPE_TIMESTAMP, 1);
        if (timer) cmd->EndQuery(timer, D3D12_QUERY_TYPE_TIMESTAMP, 2);
        // Restore every scratch image for the next recording, including
        // repeated submissions of the same command list.
        for (U i = p.n + 1; i < images.size(); ++i) {
            if (p.composeOnly && i != p.motion) continue;
            transition(cmd, images[i].Get(), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
                       D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        }
    }
};

static thread_local std::string error12;

struct Slot12 {
    Graph graph;
    uint64_t scratchBytes = 0;
    ComPtr<ID3D12Heap> scratch;
    std::vector<Resource> images;
    Dispatch work;
    bool used = false;
    Slot12(ID3D12Device *d, U w, U h, Format f, U n, const float *weights, Pipelines &shared, Variants variants,
           bool composeOnly = false)
        : graph(w, h, f, n, weights, variants, composeOnly), images(graph.images.size()), work(d, graph, shared) {}
};

struct FxD3D12 {
    ComPtr<ID3D12Device> device;
    Pipelines pipelines;
    Variants variants;
    U n;
    uint64_t limit = 0;
    std::vector<float> weights;
    std::array<std::shared_ptr<Slot12>, FX12_SLOT_COUNT> slots;
    FxD3D12(ID3D12Device *d, U count, const float *params) : device(d), pipelines(d), n(count) {
        if (params) weights.assign(params, params + 121);
    }
};
static void validateDevice(ID3D12Device *device, ID3D12DeviceChild *object) {
    ComPtr<ID3D12Device> owner;
    check(object->GetDevice(IID_PPV_ARGS(&owner)));
    if (owner.Get() != device) throw std::invalid_argument("Different D3D12 device");
}

static bool ready(FxD3D12 *fx, U slot, ID3D12Fence *fence, UINT64 value) {
    if (!fx || slot >= fx->slots.size()) throw std::invalid_argument("Invalid D3D12 slot");
    if (!fx->slots[slot] || !fx->slots[slot]->used) return true;
    if (!fence || !value) throw std::invalid_argument("Missing completion fence or nonzero value");
    validateDevice(fx->device.Get(), fence);
    auto done = fence->GetCompletedValue();
    if (done == UINT64_MAX) throw std::runtime_error("D3D12 device lost");
    return done >= value;
}

int fxReleaseSlotD3D12(FxD3D12 *fx, U slot, ID3D12Fence *fence, UINT64 value) try {
    if (!ready(fx, slot, fence, value)) return 1;
    fx->slots[slot].reset();
    return 0;
} catch (const std::exception &e) {
    error12 = e.what();
    return -1;
}

int fxBindD3D12(FxD3D12 *fx, U slot, ID3D12Resource *a, ID3D12Resource *b, ID3D12Resource *const *outputs,
                U count, ID3D12Fence *fence, UINT64 value) try {
    if (!fx || !a || !b || !outputs || count != fx->n - 1)
        throw std::invalid_argument("Expected two inputs and multiplier-1 outputs");
    if (!ready(fx, slot, fence, value)) return 1;
    auto d = fx->device.Get();
    U n = fx->n;
    auto desc = a->GetDesc();
    auto it = std::find(dxgiFormats.begin(), dxgiFormats.begin() + Luma, desc.Format);
    if (it == dxgiFormats.begin() + Luma || desc.Width > 16384)
        throw std::invalid_argument("Unsupported SDR input");
    Format input = Format(it - dxgiFormats.begin());
    auto &current = fx->slots[slot];
    bool resize = !current || current->graph.w != desc.Width || current->graph.h != desc.Height ||
                  current->graph.input != input;
    std::array<Resource, FX_MAX_FLOW_MULTIPLIER + 1> images;
    images[0] = a;
    images[1] = b;
    for (U i = 2; i <= n; ++i) {
        if (fx->variants.realtime && !outputs[i-2]) continue;
        if (!outputs[i - 2]) throw std::invalid_argument("Missing D3D12 output");
        for (U j = 0; j < i; ++j)
            if (images[j].Get() == outputs[i - 2]) throw std::invalid_argument("Aliased D3D12 texture");
        images[i] = outputs[i - 2];
    }
    for (U i = 0; i <= n; ++i) {
        if (!images[i]) continue;
        Image im{U(desc.Width), desc.Height, i < 2 ? input : outputFormat(input)};
        auto format = dxgiFormats[im.format];
        validateDevice(d, images[i].Get());
        auto info = images[i]->GetDesc();
        if (info.Dimension != D3D12_RESOURCE_DIMENSION_TEXTURE2D || info.MipLevels != 1 ||
            info.DepthOrArraySize != 1 || info.SampleDesc.Count != 1 || info.Width != im.w ||
            info.Height != im.h ||
            (fx->variants.realtime ? !matchesView(info.Format, format) : info.Format != format) ||
            (i < 2 ? (info.Flags & D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE) != 0
                   : !(info.Flags & D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)))
            throw std::invalid_argument("D3D12 texture size, format or binding mismatch");
    }
    // Do all fallible work before publishing a new binding.
    std::shared_ptr<Slot12> next;
    if (resize) {
        next = std::make_shared<Slot12>(d, U(desc.Width), desc.Height, input, n,
                                        fx->weights.empty() ? nullptr : fx->weights.data(), fx->pipelines, fx->variants);
        // Check once per format on a new layout, not per texture on every frame.
        std::array<bool, dxgiFormats.size()> checked{};
        for (const auto &im : next->graph.images) {
            if (checked[im.format]) continue;
            checked[im.format] = true;
            D3D12_FEATURE_DATA_FORMAT_SUPPORT caps{dxgiFormats[im.format]};
            check(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT, &caps, sizeof(caps)));
            const bool scratch = im.format == Luma || im.format == ByteLuma || im.format == Half;
            if (((scratch || im.format == input) && !(caps.Support1 & D3D12_FORMAT_SUPPORT1_SHADER_SAMPLE)) ||
                ((scratch || im.format == outputFormat(input)) &&
                 !(caps.Support2 & D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE)))
                throw std::invalid_argument("Unsupported D3D12 texture usage");
        }
        ScratchLayout layout;
        std::vector<D3D12_RESOURCE_DESC> descs(next->images.size());
        std::vector<UINT64> offsets(next->images.size());
        for (U i = n + 1; i < next->images.size(); ++i) {
            auto im = next->graph.images[i];
            descs[i] = {D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                        0,
                        im.w,
                        im.h,
                        1,
                        1,
                        dxgiFormats[im.format],
                        {1, 0},
                        D3D12_TEXTURE_LAYOUT_UNKNOWN,
                        D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
            const auto req = d->GetResourceAllocationInfo(0, 1, &descs[i]);
            if (req.SizeInBytes == UINT64_MAX) throw std::runtime_error("Invalid scratch texture");
            offsets[i] = layout.append(req.SizeInBytes, req.Alignment);
        }
        layout.append(0, D3D12_DEFAULT_RESOURCE_PLACEMENT_ALIGNMENT);
        checkBudget(layout.size, remaining(fx));
        next->scratchBytes = layout.size;
        D3D12_HEAP_DESC heap{
            layout.size, {D3D12_HEAP_TYPE_DEFAULT}, 0, D3D12_HEAP_FLAG_ALLOW_ONLY_NON_RT_DS_TEXTURES};
        check(d->CreateHeap(&heap, IID_PPV_ARGS(&next->scratch)));
        for (U i = n + 1; i < next->images.size(); ++i)
            check(d->CreatePlacedResource(next->scratch.Get(), offsets[i], &descs[i],
                                          D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr,
                                          IID_PPV_ARGS(&next->images[i])));
    }
    auto &active = resize ? *next : *current;
    std::copy_n(images.begin(), n + 1, active.images.begin());
    active.work.bind(d, active.graph, active.images);
    active.used = false;
    if (resize) current.swap(next);
    return 0;
} catch (const std::exception &e) {
    error12 = e.what();
    return -1;
}

UINT64 fxScratchBytesD3D12(const FxD3D12 *fx) { return fx ? usage(fx) : 0; }
int fxSetScratchLimitD3D12(FxD3D12 *fx, UINT64 limit) {
    if (!fx || (limit && usage(fx) > limit)) {
        error12 = "Invalid context or scratch limit below live usage";
        return -1;
    }
    fx->limit = limit;
    return 0;
}

FxD3D12 *fxCreateD3D12(ID3D12Device *d, ID3D12Resource *a, ID3D12Resource *b, U n, ID3D12Resource *const *outputs,
                       U count, const float *weights) {
    return fxCreateBudgetedD3D12(d, a, b, n, outputs, count, weights, 0);
}

FxD3D12 *fxCreateBudgetedD3D12(ID3D12Device *d, ID3D12Resource *a, ID3D12Resource *b, U n,
                               ID3D12Resource *const *outputs, U count, const float *weights, UINT64 limit) {
    return fxCreateD3D12Ex(d, a, b, n, outputs, count, weights, limit, FX_COLOR_SDR);
}

FxD3D12 *fxCreateD3D12Ex(ID3D12Device *d, ID3D12Resource *a, ID3D12Resource *b, U n,
                               ID3D12Resource *const *outputs, U count, const float *weights, UINT64 limit, U color) try {
    if (color > FX_COLOR_HDR10_PQ || (color && weights))
        throw std::invalid_argument("Invalid encoding or model with HDR");
    if (!d || n < 2 || n > FX_MAX_FLOW_MULTIPLIER || count != n - 1 || (weights && n != 2))
        throw std::invalid_argument("Invalid D3D12 device, multiplier, model or output count");
    auto fx = std::make_unique<FxD3D12>(d, n, weights);
    fx->variants.color = color;
    fx->limit = limit;
    if (fxBindD3D12(fx.get(), 0, a, b, outputs, count, nullptr, 0)) return nullptr;
    return fx.release();
} catch (const std::exception &e) {
    error12 = e.what();
    return nullptr;
}

int fxRecordD3D12(FxD3D12 *fx, ID3D12GraphicsCommandList *cmd) { return fxRecordSlotD3D12(fx, 0, cmd); }
int fxRecordSlotD3D12(FxD3D12 *fx, U slot, ID3D12GraphicsCommandList *cmd) try {
    if (!fx || !cmd ||
        (cmd->GetType() != D3D12_COMMAND_LIST_TYPE_DIRECT && cmd->GetType() != D3D12_COMMAND_LIST_TYPE_COMPUTE))
        throw std::invalid_argument("Expected a context and a compute-capable list");
    validateDevice(fx->device.Get(), cmd);
    if (slot >= fx->slots.size() || !fx->slots[slot]) throw std::invalid_argument("Unbound D3D12 slot");
    auto &active = *fx->slots[slot];
    active.work.record(cmd, active.graph, active.images);
    active.used = true;
    return 0;
} catch (const std::exception &e) {
    error12 = e.what();
    return -1;
}
void fxDestroyD3D12(FxD3D12 *fx) { delete fx; }
const char *fxErrorD3D12() { return error12.c_str(); }

#include "realtime_d3d12.inl"
