#include "dispatch_graph.h"
#include "frayxel_d3d12.h"
#include "dxil.h"
#include <memory>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>

using namespace sdr;
using Microsoft::WRL::ComPtr;
using Resource = ComPtr<ID3D12Resource>;

static void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("D3D12 failure " + std::to_string(hr));
}

static void transition(ID3D12GraphicsCommandList *cmd, ID3D12Resource *texture, D3D12_RESOURCE_STATES before,
                       D3D12_RESOURCE_STATES after) {
    D3D12_RESOURCE_BARRIER b{};
    b.Transition = {texture, 0, before, after};
    cmd->ResourceBarrier(1, &b);
}

// Immutable descriptors and constants. Keep this arena alive
// until the fence for the recorded commands completes.
struct Dispatch {
    ComPtr<ID3D12RootSignature> root;
    ComPtr<ID3D12DescriptorHeap> heap;
    Resource constants;
    std::vector<ComPtr<ID3D12PipelineState>> shaders;
    U stride;

    Dispatch(ID3D12Device *d, const Graph &p, const std::vector<Resource> &images) {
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
        D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, U(p.passes.size()) * 8,
                                      D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
        check(d->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&heap)));
        stride = d->GetDescriptorHandleIncrementSize(hd.Type);
        auto cpu = heap->GetCPUDescriptorHandleForHeapStart();
        constants = buffer(d, p.passes.size() * sizeof(Settings), false);
        void *data;
        check(constants->Map(0, nullptr, &data));
        for (size_t i = 0; i < p.passes.size(); ++i)
            std::memcpy(static_cast<uint8_t *>(data) + i * sizeof(Settings), &p.passes[i].data, sizeof(Settings));
        constants->Unmap(0, nullptr);
        for (const auto &pass : p.passes) {
            for (auto id : pass.inputs) {
                d->CreateShaderResourceView(images[id].Get(), nullptr, cpu);
                cpu.ptr += stride;
            }
            for (U i = 0; i < 4; ++i) {
                D3D12_UNORDERED_ACCESS_VIEW_DESC uav{};
                uav.Format = dxgiFormats[p.images[pass.output].format];
                uav.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
                auto target = i == pass.slot ? images[pass.output].Get() : nullptr;
                if (i == 3 && pass.mirror) target = images[pass.mirror].Get();
                d->CreateUnorderedAccessView(target, nullptr, &uav, cpu);
                cpu.ptr += stride;
            }
            auto prev = std::find_if(p.passes.begin(), p.passes.begin() + shaders.size(),
                                     [&](const Pass &other) { return !std::strcmp(other.name, pass.name); });
            if (prev != p.passes.begin() + shaders.size()) {
                shaders.push_back(shaders[prev - p.passes.begin()]);
                continue;
            }
            auto code = kernel(pass.name);
            D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};
            ps.pRootSignature = root.Get();
            ps.CS = {code.data, code.size};
            ComPtr<ID3D12PipelineState> pipeline;
            check(d->CreateComputePipelineState(&ps, IID_PPV_ARGS(&pipeline)));
            shaders.push_back(pipeline);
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
    void record(ID3D12GraphicsCommandList *cmd, const Graph &p, const std::vector<Resource> &images) {
        cmd->SetComputeRootSignature(root.Get());
        cmd->SetDescriptorHeaps(1, heap.GetAddressOf());
        auto gpu = heap->GetGPUDescriptorHandleForHeapStart();
        for (size_t i = 0; i < p.passes.size(); ++i) {
            const auto &pass = p.passes[i];
            cmd->SetPipelineState(shaders[i].Get());
            cmd->SetComputeRootConstantBufferView(0, constants->GetGPUVirtualAddress() + i * sizeof(Settings));
            cmd->SetComputeRootDescriptorTable(1, gpu);
            cmd->Dispatch(pass.x, pass.y, 1);
            if (pass.slot != 2)
                transition(cmd, images[pass.output].Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                           D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            gpu.ptr += stride * 8;
        }
        // Restore every scratch image for the next recording, including
        // repeated submissions of the same command list.
        for (U i = p.n + 1; i < images.size(); ++i)
            transition(cmd, images[i].Get(), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
                       D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    }
};

static thread_local std::string error12;

struct FxD3D12 {
    ComPtr<ID3D12Device> device;
    Graph graph;
    std::vector<Resource> images;
    std::unique_ptr<Dispatch> work;
    FxD3D12(ID3D12Device *d, U w, U h, Format format, U n, const float *weights)
        : device(d), graph(w, h, format, n, weights), images(graph.images.size()) {}
};

static void validateDevice(ID3D12Device *device, ID3D12DeviceChild *object) {
    ComPtr<ID3D12Device> owner;
    check(object->GetDevice(IID_PPV_ARGS(&owner)));
    if (owner.Get() != device) throw std::invalid_argument("Different D3D12 device");
}

FxD3D12 *fxCreateD3D12(ID3D12Device *d, ID3D12Resource *a, ID3D12Resource *b, U n, ID3D12Resource *const *outputs,
                       U count, const float *weights) try {
    if (!d || !a || !b || !outputs || n < 2 || n > 4 || count != n - 1)
        throw std::invalid_argument("Expected a device, two inputs and multiplier-1 outputs");
    auto desc = a->GetDesc();
    auto it = std::find(dxgiFormats.begin(), dxgiFormats.begin() + Luma, desc.Format);
    if (it == dxgiFormats.begin() + Luma || desc.Width > 16384)
        throw std::invalid_argument("Unsupported SDR input");
    auto fx =
        std::make_unique<FxD3D12>(d, U(desc.Width), desc.Height, Format(it - dxgiFormats.begin()), n, weights);
    auto &images = fx->images;
    images[0] = a;
    images[1] = b;
    for (U i = 2; i <= n; ++i) {
        if (!outputs[i - 2]) throw std::invalid_argument("Missing D3D12 output");
        for (U j = 0; j < i; ++j)
            if (images[j].Get() == outputs[i - 2]) throw std::invalid_argument("Aliased D3D12 texture");
        images[i] = outputs[i - 2];
    }
    for (U i = 0; i < images.size(); ++i) {
        auto im = fx->graph.images[i];
        auto format = dxgiFormats[im.format];
        D3D12_FEATURE_DATA_FORMAT_SUPPORT caps{format};
        check(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT, &caps, sizeof(caps)));
        if ((i >= 2 && !(caps.Support2 & D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE)) ||
            ((i < 2 || i > n) && !(caps.Support1 & D3D12_FORMAT_SUPPORT1_SHADER_SAMPLE)))
            throw std::invalid_argument("Unsupported D3D12 texture usage");
        if (i <= n) {
            validateDevice(d, images[i].Get());
            auto info = images[i]->GetDesc();
            if (info.Dimension != D3D12_RESOURCE_DIMENSION_TEXTURE2D || info.MipLevels != 1 ||
                info.DepthOrArraySize != 1 || info.SampleDesc.Count != 1 || info.Width != im.w ||
                info.Height != im.h || info.Format != format ||
                (i < 2 ? (info.Flags & D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE) != 0
                       : !(info.Flags & D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)))
                throw std::invalid_argument("D3D12 texture size, format or binding mismatch");
        } else {
            D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
            D3D12_RESOURCE_DESC resource{D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                                         0,
                                         im.w,
                                         im.h,
                                         1,
                                         1,
                                         format,
                                         {1, 0},
                                         D3D12_TEXTURE_LAYOUT_UNKNOWN,
                                         D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
            check(d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &resource,
                                             D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr,
                                             IID_PPV_ARGS(&images[i])));
        }
    }
    fx->work = std::make_unique<Dispatch>(d, fx->graph, images);
    return fx.release();
} catch (const std::exception &e) {
    error12 = e.what();
    return nullptr;
}

int fxRecordD3D12(FxD3D12 *fx, ID3D12GraphicsCommandList *cmd) try {
    if (!fx || !cmd ||
        (cmd->GetType() != D3D12_COMMAND_LIST_TYPE_DIRECT && cmd->GetType() != D3D12_COMMAND_LIST_TYPE_COMPUTE))
        throw std::invalid_argument("Expected a context and a compute-capable list");
    validateDevice(fx->device.Get(), cmd);
    fx->work->record(cmd, fx->graph, fx->images);
    return 0;
} catch (const std::exception &e) {
    error12 = e.what();
    return -1;
}
void fxDestroyD3D12(FxD3D12 *fx) { delete fx; }
const char *fxErrorD3D12() { return error12.c_str(); }
