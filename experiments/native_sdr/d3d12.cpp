#include "plan.h"
#include <d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>

using namespace sdr;
using Microsoft::WRL::ComPtr;
using Resource = ComPtr<ID3D12Resource>;
constexpr DXGI_FORMAT formats[]{DXGI_FORMAT_R8G8B8A8_UNORM,     DXGI_FORMAT_B8G8R8A8_UNORM,
                                DXGI_FORMAT_R10G10B10A2_UNORM,  DXGI_FORMAT_R16G16B16A16_UNORM,
                                DXGI_FORMAT_R16G16B16A16_FLOAT, DXGI_FORMAT_R16G16_FLOAT};

static void check(HRESULT hr) {
    if (FAILED(hr)) throw std::runtime_error("D3D12 failure " + std::to_string(hr));
}

static void transition(ID3D12GraphicsCommandList *cmd, ID3D12Resource *texture, D3D12_RESOURCE_STATES before,
                       D3D12_RESOURCE_STATES after) {
    D3D12_RESOURCE_BARRIER b{};
    b.Transition = {texture, 0, before, after};
    cmd->ResourceBarrier(1, &b);
}

// A single-use descriptor arena. Never rewrite its descriptors or constants
// until the fence for the recorded commands completes.
struct Dispatch {
    ComPtr<ID3D12RootSignature> root;
    ComPtr<ID3D12DescriptorHeap> heap;
    Resource constants;
    std::vector<ComPtr<ID3D12PipelineState>> shaders;
    U stride;

    Dispatch(ID3D12Device *d, const Plan &p, const std::vector<Resource> &images) {
        D3D12_DESCRIPTOR_RANGE ranges[]{{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 4, 0, 0, 0},
                                        {D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 3, 0, 0, 4}};
        D3D12_ROOT_PARAMETER params[2]{};
        params[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
        params[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        params[1].DescriptorTable = {2, ranges};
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
        D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, U(p.passes.size()) * 7,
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
            for (U i = 0; i < 3; ++i) {
                D3D12_UNORDERED_ACCESS_VIEW_DESC uav{};
                uav.Format = formats[p.images[pass.output].format];
                uav.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
                d->CreateUnorderedAccessView(i == pass.slot ? images[pass.output].Get() : nullptr, nullptr, &uav,
                                             cpu);
                cpu.ptr += stride;
            }
            auto code = read(std::string("shaders/") + pass.name + ".dxil");
            D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};
            ps.pRootSignature = root.Get();
            ps.CS = {code.data(), code.size()};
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
    void record(ID3D12GraphicsCommandList *cmd, const Plan &p, const std::vector<Resource> &images) {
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
            gpu.ptr += stride * 7;
        }
    }
};

int main(int argc, char **argv) try {
    Plan p(argc, argv);
    ComPtr<IDXGIFactory1> factory;
    ComPtr<IDXGIAdapter1> adapter;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    check(factory->EnumAdapters1(p.adapter, &adapter));
    DXGI_ADAPTER_DESC1 info{};
    check(adapter->GetDesc1(&info));
    std::wcerr << info.Description << '\n';
    ComPtr<ID3D12Device> d;
    check(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&d)));
    D3D12_COMMAND_QUEUE_DESC queueDesc{D3D12_COMMAND_LIST_TYPE_COMPUTE};
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> cmd;
    check(d->CreateCommandQueue(&queueDesc, IID_PPV_ARGS(&queue)));
    check(d->CreateCommandAllocator(queueDesc.Type, IID_PPV_ARGS(&allocator)));
    check(d->CreateCommandList(0, queueDesc.Type, allocator.Get(), nullptr, IID_PPV_ARGS(&cmd)));
    std::vector<Resource> images(p.images.size());
    for (U i = 0; i < images.size(); ++i) {
        auto im = p.images[i];
        D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
        D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                                 0,
                                 im.w,
                                 im.h,
                                 1,
                                 1,
                                 formats[im.format],
                                 {1, 0},
                                 D3D12_TEXTURE_LAYOUT_UNKNOWN,
                                 i < 2 ? D3D12_RESOURCE_FLAG_NONE : D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
        D3D12_FEATURE_DATA_FORMAT_SUPPORT support{desc.Format};
        check(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT, &support, sizeof(support)));
        if (i >= 2 && !(support.Support2 & D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))
            throw std::runtime_error("Missing typed UAV store");
        check(d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                         i < 2 ? D3D12_RESOURCE_STATE_COPY_DEST
                                               : D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                         nullptr, IID_PPV_ARGS(&images[i])));
    }
    Dispatch work(d.Get(), p, images);
    const U pitch = (p.pitch + 255) & ~255u;
    const size_t frame = (size_t(pitch) * p.h + 511) & ~size_t(511);
    auto upload = Dispatch::buffer(d.Get(), 2 * frame, false);
    auto output = Dispatch::buffer(d.Get(), (p.n - 1) * frame, true);
    void *data;
    check(upload->Map(0, nullptr, &data));
    for (U i = 0; i < 2; ++i)
        for (U y = 0; y < p.h; ++y)
            std::memcpy(static_cast<uint8_t *>(data) + frame * i + pitch * y,
                        p.pair.data() + p.bytes() * i + p.pitch * y, p.pitch);
    upload->Unmap(0, nullptr);
    auto transfer = [&](U i, bool input) {
        U id = input ? i : i + 2;
        D3D12_TEXTURE_COPY_LOCATION mem{}, tex{};
        mem.pResource = input ? upload.Get() : output.Get();
        mem.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        mem.PlacedFootprint = {i * frame, {formats[p.images[id].format], p.w, p.h, 1, pitch}};
        tex.pResource = images[id].Get();
        tex.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        if (input) {
            cmd->CopyTextureRegion(&tex, 0, 0, 0, &mem, nullptr);
            transition(cmd.Get(), tex.pResource, D3D12_RESOURCE_STATE_COPY_DEST,
                       D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        } else {
            transition(cmd.Get(), tex.pResource, D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                       D3D12_RESOURCE_STATE_COPY_SOURCE);
            cmd->CopyTextureRegion(&mem, 0, 0, 0, &tex, nullptr);
        }
    };
    transfer(0, true);
    transfer(1, true);
    work.record(cmd.Get(), p, images);
    for (U i = 0; i < p.n - 1; ++i)
        transfer(i, false);
    check(cmd->Close());
    ComPtr<ID3D12Fence> fence;
    check(d->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
    ID3D12CommandList *lists[]{cmd.Get()};
    queue->ExecuteCommandLists(1, lists);
    check(queue->Signal(fence.Get(), 1));
    check(fence->SetEventOnCompletion(1, nullptr));
    check(d->GetDeviceRemovedReason());
    Bytes result(p.bytes() * (p.n - 1));
    check(output->Map(0, nullptr, &data));
    for (U i = 0; i < p.n - 1; ++i)
        for (U y = 0; y < p.h; ++y)
            std::memcpy(result.data() + p.bytes() * i + p.pitch * y,
                        static_cast<uint8_t *>(data) + frame * i + pitch * y, p.pitch);
    output->Unmap(0, nullptr);
    p.save(result);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
