#pragma once
#include <frayxel_rt_d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
using Api = FxRtApi12;
using Stream = FxRtStream12;
using Input = FxRtInput12;
using GetApi = FxRtGetApi12Fn;
constexpr auto dllName = L"frayxel_d3d12.dll";
constexpr auto symbol = "fxGetRealtimeApiD3D12";
using RecordPhases = FxRtRecordPhases12Fn;
constexpr auto phaseSymbol = "fxRecordPhasesD3D12";
#ifndef FRAYXEL_DYNAMIC
constexpr auto directPhases = &fxRecordPhasesD3D12;
constexpr auto direct = &fxGetRealtimeApiD3D12;
#endif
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

struct Host {
    ComPtr<ID3D12Device> d;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> cmd;
    ComPtr<ID3D12Fence> fence;
    UINT64 serial = 0;
    Resource image[2 + FX_MAX_OUTPUTS], upload;
    U w, h, pitch, bpp;
    static constexpr auto unorm16 = DXGI_FORMAT_R16G16B16A16_UNORM;
    static constexpr auto float16 = DXGI_FORMAT_R16G16B16A16_FLOAT;
    DXGI_FORMAT format;
    static constexpr auto rgba = DXGI_FORMAT_R8G8B8A8_UNORM;
    static constexpr auto rgb10 = DXGI_FORMAT_R10G10B10A2_UNORM;
    static constexpr auto bgra = DXGI_FORMAT_B8G8R8A8_UNORM;
    void open(U index) {
        ComPtr<IDXGIFactory1> factory;
        ComPtr<IDXGIAdapter1> adapter;
        check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        check(factory->EnumAdapters1(index, &adapter));
        DXGI_ADAPTER_DESC1 desc{};
        check(adapter->GetDesc1(&desc));
        std::wcerr << desc.Description << '\n';
        check(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&d)));
        D3D12_COMMAND_QUEUE_DESC q{D3D12_COMMAND_LIST_TYPE_DIRECT};
        check(d->CreateCommandQueue(&q, IID_PPV_ARGS(&queue)));
        check(d->CreateCommandAllocator(q.Type, IID_PPV_ARGS(&allocator)));
        check(d->CreateCommandList(0, q.Type, allocator.Get(), nullptr, IID_PPV_ARGS(&cmd)));
        check(cmd->Close());
        check(d->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
    }
    void resize(U width, U height, DXGI_FORMAT fmt) {
        w = width;
        h = height;
        format = fmt;
        bpp = fmt == unorm16 || fmt == float16 ? 8 : 4;
        pitch = (w * bpp + 511) & ~511u;
        upload = buffer(d.Get(), pitch * h * 2, false);
        for (U i = 0; i < 2 + FX_MAX_OUTPUTS; ++i) {
            D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
            D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                                     0,
                                     w,
                                     h,
                                     1,
                                     1,
                                     i >= 2 && fmt == bgra ? rgba : fmt,
                                     {1, 0},
                                     D3D12_TEXTURE_LAYOUT_UNKNOWN,
                                     i < 2 ? D3D12_RESOURCE_FLAG_NONE
                                           : D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
            check(d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                             i < 2 ? D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE
                                                   : D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                             nullptr, IID_PPV_ARGS(&image[i])));
        }
    }
    int caps(Api &api, FxRtCaps *out) { return api.getCaps(queue.Get(), out); }
    int create(Api &api, FxRtConfig &c, Stream **out, uint64_t limit = 0) {
        return api.create(queue.Get(), &c, limit, out);
    }
    void begin() {
        check(allocator->Reset());
        check(cmd->Reset(allocator.Get(), nullptr));
    }
    void fill(U id, U i = 0, decltype(&fillRow) writeRow = fillRow) {
        void *data;
        check(upload->Map(0, nullptr, &data));
        U offset = i * pitch * h;
        for (U y = 0; y < h; ++y)
            writeRow(static_cast<U *>(data) + (offset + y * pitch) / 4, w, y, id, bpp, format == float16);
        upload->Unmap(0, nullptr);
        D3D12_TEXTURE_COPY_LOCATION src{upload.Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
        src.PlacedFootprint = {offset, {format, w, h, 1, pitch}};
        D3D12_TEXTURE_COPY_LOCATION dst{image[i].Get()};
        transition(cmd.Get(), dst.pResource, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
                   D3D12_RESOURCE_STATE_COPY_DEST);
        cmd->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
        transition(cmd.Get(), dst.pResource, D3D12_RESOURCE_STATE_COPY_DEST,
                   D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    }
    Input input(U id, U rate, U mask) {
        Input in{sizeof(in), 0, rate, mask, id, id};
        in.commands = cmd.Get();
        in.current = image[0].Get();
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
            if (mask & (1u << j)) in.outputs[j] = image[j + 2].Get();
        return in;
    }
    void discard() { check(cmd->Close()); }
    void submit(U = 0) {
        check(cmd->Close());
        ID3D12CommandList *lists[]{cmd.Get()};
        queue->ExecuteCommandLists(1, lists);
        check(queue->Signal(fence.Get(), ++serial));
    }
    int commit(Api &api, Stream *s, U slot) { return api.submitted(s, slot, fence.Get(), serial); }
    void wait() {
        check(fence->SetEventOnCompletion(serial, nullptr));
        check(d->GetDeviceRemovedReason());
    }
};
