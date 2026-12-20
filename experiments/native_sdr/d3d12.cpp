#include "plan.h"
#include "frayxel_d3d12.h"
#include <filesystem>
#include <memory>
#include <type_traits>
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

static Resource buffer(ID3D12Device *d, size_t size, bool readback) {
    D3D12_HEAP_PROPERTIES heap{readback ? D3D12_HEAP_TYPE_READBACK : D3D12_HEAP_TYPE_UPLOAD};
    D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_BUFFER, 0, size, 1, 1, 1, DXGI_FORMAT_UNKNOWN, {1, 0},
                             D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
    Resource result;
    check(
        d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                   readback ? D3D12_RESOURCE_STATE_COPY_DEST : D3D12_RESOURCE_STATE_GENERIC_READ,
                                   nullptr, IID_PPV_ARGS(&result)));
    return result;
}

#include "stress_d3d12.h"

int main(int argc, char **argv) try {
    bool dynamic = argc == 4 && std::string(argv[2]) == "--stress";
    if (argc < 2) throw std::invalid_argument("Missing adapter");
    ComPtr<IDXGIFactory1> factory;
    ComPtr<IDXGIAdapter1> adapter;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    check(factory->EnumAdapters1(std::stoul(argv[1]), &adapter));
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
    if (dynamic) {
        stress::Host12 host{d.Get(), queue.Get(), allocator.Get(), cmd.Get()};
        host.init();
        stress::run(host, stress::options(argv[3]), &info.AdapterLuid);
        return 0;
    }
    bool rebind = argc == 9 && std::string(argv[8]) == "--rebind";
    // Optional final argument after --bench: a baseline DLL. Alternate both
    // versions on one device and queue so clock changes affect them equally.
    const bool compare = argc == 10 && std::string(argv[8]) == "--bench";
    Plan p(argc - int(rebind) - int(compare), argv);
    std::vector<Resource> images(p.n + 1);
    for (U i = 0; i < images.size(); ++i) {
        auto im = p.images[i];
        D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
        D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                                 0,
                                 im.w,
                                 im.h,
                                 1,
                                 1,
                                 dxgiFormats[im.format],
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
    ID3D12Resource *outputs[FX_MAX_OUTPUTS]{};
    for (U i = 0; i < p.n - 1; ++i)
        outputs[i] = images[2 + i].Get();
    if (fxCreateD3D12(d.Get(), images[0].Get(), images[1].Get(), p.n, outputs, 0, nullptr) ||
        !fxRecordD3D12(nullptr, cmd.Get()))
        throw std::runtime_error("Invalid D3D12 arguments accepted");
    std::unique_ptr<FxD3D12, decltype(&fxDestroyD3D12)> work(fxCreateD3D12Ex(d.Get(), images[0].Get(),
                                                                           images[1].Get(), p.n, outputs, p.n - 1,
                                                                           p.model ? p.weights.data() : nullptr, 0, p.color),
                                                             fxDestroyD3D12);
    if (!work) throw std::runtime_error(fxErrorD3D12());
    std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> module(nullptr, FreeLibrary);
    decltype(work) baseline(nullptr, fxDestroyD3D12);
    decltype(&fxRecordD3D12) recordBase = nullptr;
    if (compare) {
        auto path = std::filesystem::absolute(argv[9]);
        auto current = GetModuleHandleW(L"frayxel_d3d12.dll");
        module.reset(LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                                          LOAD_LIBRARY_SEARCH_SYSTEM32));
        if (!module || module.get() == current)
            throw std::runtime_error("Expected a separate D3D12 baseline DLL");
        auto create = reinterpret_cast<decltype(&fxCreateD3D12)>(GetProcAddress(module.get(), "fxCreateD3D12"));
        auto destroy = reinterpret_cast<decltype(&fxDestroyD3D12)>(GetProcAddress(module.get(), "fxDestroyD3D12"));
        recordBase = reinterpret_cast<decltype(recordBase)>(GetProcAddress(module.get(), "fxRecordD3D12"));
        if (!create || !destroy || !recordBase) throw std::runtime_error("Missing D3D12 baseline entry points");
        baseline = decltype(work)(create(d.Get(), images[0].Get(), images[1].Get(), p.n, outputs,
                                         p.n - 1, p.model ? p.weights.data() : nullptr), destroy);
        if (!baseline) throw std::runtime_error("Baseline context creation failed");
    }
    const U pitch = (p.pitch + 255) & ~255u;
    const size_t frame = (size_t(pitch) * p.h + 511) & ~size_t(511);
    auto upload = buffer(d.Get(), 2 * frame, false);
    auto output = buffer(d.Get(), (p.n - 1) * frame, true);
    void *data;
    check(upload->Map(0, nullptr, &data));
    for (U i = 0; i < 2; ++i)
        for (U y = 0; y < p.h; ++y)
            std::memcpy(static_cast<uint8_t *>(data) + frame * i + pitch * y,
                        p.pair.data() + p.bytes() * i + p.pitch * y, p.pitch);
    upload->Unmap(0, nullptr);
    auto transfer = [&](U i, bool input, bool seed = false) {
        U id = input ? i : i + 2;
        D3D12_TEXTURE_COPY_LOCATION mem{}, tex{};
        mem.pResource = input ? upload.Get() : output.Get();
        mem.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        mem.PlacedFootprint = {seed ? 0 : i * frame, {dxgiFormats[p.images[id].format], p.w, p.h, 1, pitch}};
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
    transfer(1, true, p.bench);
    auto record = [&] {
        if (fxRecordD3D12(work.get(), cmd.Get())) throw std::runtime_error(fxErrorD3D12());
    };
    ComPtr<ID3D12Fence> fence;
    check(d->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
    UINT64 serial = 0;
    auto submit = [&] {
        check(cmd->Close());
        ID3D12CommandList *lists[]{cmd.Get()};
        queue->ExecuteCommandLists(1, lists);
        check(queue->Signal(fence.Get(), ++serial));
        check(fence->SetEventOnCompletion(serial, nullptr));
        check(d->GetDeviceRemovedReason());
    };
    if (rebind) {
        // Seed old views with A,A and reverse temporal destinations before restoring A,B.
        std::reverse(outputs, outputs + p.n - 1);
        if (fxBindD3D12(work.get(), 0, images[0].Get(), images[0].Get(), outputs, p.n - 1, nullptr, 0))
            throw std::runtime_error(fxErrorD3D12());
        record();
        submit();
        check(allocator->Reset());
        check(cmd->Reset(allocator.Get(), nullptr));
        std::reverse(outputs, outputs + p.n - 1);
        if (fxBindD3D12(work.get(), 0, images[0].Get(), images[1].Get(), outputs, p.n - 1, fence.Get(), serial))
            throw std::runtime_error(fxErrorD3D12());
        D3D12_RESOURCE_BARRIER order{};
        order.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV;
        cmd->ResourceBarrier(1, &order);
    }
    ComPtr<ID3D12QueryHeap> queries;
    Resource timestamps;
    constexpr U count = Plan::batches + 1;
    UINT64 freq = 0;
    if (p.bench) {
        // Seed the same bindings with A,A, then replace the contents of B.
        record();
        transition(cmd.Get(), images[1].Get(), D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
                   D3D12_RESOURCE_STATE_COPY_DEST);
        transfer(1, true);
        check(queue->GetTimestampFrequency(&freq));
        if (!freq) throw std::runtime_error("Missing GPU timestamp frequency");
        D3D12_QUERY_HEAP_DESC q{D3D12_QUERY_HEAP_TYPE_TIMESTAMP, count};
        check(d->CreateQueryHeap(&q, IID_PPV_ARGS(&queries)));
        timestamps = buffer(d.Get(), count * sizeof(UINT64), true);
        cmd->EndQuery(queries.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0);
        for (U i = 0; i < Plan::batches; ++i) {
            D3D12_RESOURCE_BARRIER order{};
            order.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV;
            cmd->ResourceBarrier(1, &order);
            // New, base, base, new. The last batch is always the current DLL.
            if (baseline && (i % 4 == 1 || i % 4 == 2)) {
                if (recordBase(baseline.get(), cmd.Get())) throw std::runtime_error("Baseline recording failed");
            } else {
                record();
            }
            cmd->EndQuery(queries.Get(), D3D12_QUERY_TYPE_TIMESTAMP, i + 1);
        }
        cmd->ResolveQueryData(queries.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0, count, timestamps.Get(), 0);
    } else
        record();
    for (U i = 0; i < p.n - 1; ++i)
        transfer(i, false);
    submit();
    if (p.bench) {
        check(timestamps->Map(0, nullptr, &data));
        p.times(static_cast<const UINT64 *>(data), 1000.0 / freq);
        timestamps->Unmap(0, nullptr);
    }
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
