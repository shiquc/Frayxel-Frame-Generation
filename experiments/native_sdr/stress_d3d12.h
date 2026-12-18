#pragma once
#include "stress.h"
namespace sdr::stress {
struct Host12 {
    ID3D12Device *d;
    ID3D12CommandQueue *queue;
    ID3D12CommandAllocator *allocator;
    ID3D12GraphicsCommandList *cmd;
    ComPtr<ID3D12Fence> fence;
    UINT64 serial = 0;
    Resource images[4][5], upload[4], readback;
    std::unique_ptr<FxD3D12, decltype(&fxDestroyD3D12)> fx{nullptr, fxDestroyD3D12};

    bool outstanding = false;
    ~Host12() {
        if (outstanding && SUCCEEDED(queue->Signal(fence.Get(), serial + 1)))
            fence->SetEventOnCompletion(serial + 1, nullptr);
    }
    void init() {
        check(d->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
        readback = buffer(d, total, true);
        for (U k = 0; k < 4; ++k) {
            auto sc = scenes[k];
            U pitch = (sc.w * 4 + 255) & ~255u, bytes = (pitch * sc.h + 511) & ~511u;
            upload[k] = buffer(d, 2 * bytes, false);
            void *ptr;
            check(upload[k]->Map(0, nullptr, &ptr));
            for (U i = 0; i < 2; ++i)
                for (U y = 0; y < sc.h; ++y)
                    for (U x = 0; x < sc.w; ++x)
                        static_cast<U *>(ptr)[(i * bytes + y * pitch) / 4 + x] = sc.pixel(i, x, y);
            upload[k]->Unmap(0, nullptr);
            for (U i = 0; i < 5; ++i) {
                D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
                D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_TEXTURE2D,
                                         0,
                                         sc.w,
                                         sc.h,
                                         1,
                                         1,
                                         dxgiFormats[sc.fmt],
                                         {1, 0},
                                         D3D12_TEXTURE_LAYOUT_UNKNOWN,
                                         i < 2 ? D3D12_RESOURCE_FLAG_NONE
                                               : D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
                check(d->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                                 i < 2 ? D3D12_RESOURCE_STATE_COPY_DEST
                                                       : D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                                 nullptr, IID_PPV_ARGS(&images[k][i])));
                if (i >= 2) continue;
                D3D12_TEXTURE_COPY_LOCATION src{upload[k].Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
                src.PlacedFootprint = {i * bytes, {desc.Format, sc.w, sc.h, 1, pitch}};
                D3D12_TEXTURE_COPY_LOCATION dst{images[k][i].Get()};
                cmd->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
                transition(cmd, dst.pResource, D3D12_RESOURCE_STATE_COPY_DEST,
                           D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            }
        }
        auto &im = images[0];
        ID3D12Resource *out[]{im[2].Get(), im[3].Get(), im[4].Get()};
        fx.reset(fxCreateBudgetedD3D12(d, im[0].Get(), im[1].Get(), 4, out, 3, nullptr, 1));
        require(!fx, "Underfunded create accepted");
        fx.reset(fxCreateBudgetedD3D12(d, im[0].Get(), im[1].Get(), 4, out, 3, nullptr, budget));
        require(bool(fx), fxErrorD3D12());
        require(fxRecordSlotD3D12(fx.get(), 3, cmd) == -1, "Bad slot accepted");
    }
    void begin() {
        if (!serial) return;
        check(allocator->Reset());
        check(cmd->Reset(allocator, nullptr));
    }
    uint64_t bytes() const { return fxScratchBytesD3D12(fx.get()); }
    void record(Job j) {
        auto &im = images[j.scene];
        auto sc = scenes[j.scene];
        ID3D12Resource *out[]{im[j.dest(0)].Get(), im[j.dest(1)].Get(), im[j.dest(2)].Get()};
        auto bind = [&](UINT64 value) {
            return fxBindD3D12(fx.get(), j.slot, im[j.a()].Get(), im[j.b()].Get(), out, 3,
                               value ? fence.Get() : nullptr, value);
        };
        if (j.timed([&] { return bind(serial); })) throw std::runtime_error(fxErrorD3D12());
        if (serial == 0) {
            if (j.slot == 0) {
                auto live = bytes();
                require(live && !fxSetScratchLimitD3D12(fx.get(), live), "Exact budget rejected");
                require(fxSetScratchLimitD3D12(fx.get(), live - 1) == -1, "Invalid budget accepted");
                auto &other = images[(j.scene + 1) % 4];
                ID3D12Resource *dst[]{other[2].Get(), other[3].Get(), other[4].Get()};
                int rc = fxBindD3D12(fx.get(), 0, other[0].Get(), other[1].Get(), dst, 3, nullptr, 0);
                require(rc == -1 && bytes() == live, "Over-budget rebind changed slot");
                require(!fxSetScratchLimitD3D12(fx.get(), budget), "Budget restore failed");
            }
            auto saved = out[1];
            out[1] = out[0];
            require(bind(0) == -1, "Aliased outputs accepted");
            out[1] = saved;
        }
        if (fxRecordSlotD3D12(fx.get(), j.slot, cmd)) throw std::runtime_error(fxErrorD3D12());
        require(bind(serial + 1) == 1 && fxReleaseSlotD3D12(fx.get(), j.slot, fence.Get(), serial + 1) == 1,
                "Pending slot modified");
        if (!serial) require(bind(0) == -1, "Missing fence accepted");
        for (U i = 0; i < 3; ++i) {
            D3D12_TEXTURE_COPY_LOCATION dst{readback.Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
            dst.PlacedFootprint = {j.offset(i), {dxgiFormats[sc.fmt], side, side, 1, stride}};
            D3D12_TEXTURE_COPY_LOCATION src{out[i]};
            D3D12_BOX box{sc.w / 2, sc.h / 2, 0, sc.w / 2 + side, sc.h / 2 + side, 1};
            transition(cmd, out[i], D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
            cmd->CopyTextureRegion(&dst, 0, 0, 0, &src, &box);
            transition(cmd, out[i], D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        }
    }
    void enqueue() {
        check(cmd->Close());
        ID3D12CommandList *lists[]{cmd};
        queue->ExecuteCommandLists(1, lists);
        outstanding = true;
    }
    void advance(U) {
        enqueue();
        // Reset only the list. Its allocator retains the pending commands.
        check(cmd->Reset(allocator, nullptr));
    }
    const uint8_t *submit() {
        enqueue();
        check(queue->Signal(fence.Get(), ++serial));
        check(fence->SetEventOnCompletion(serial, nullptr));
        check(d->GetDeviceRemovedReason());
        outstanding = false;
        void *ptr;
        check(readback->Map(0, nullptr, &ptr));
        return static_cast<const uint8_t *>(ptr);
    }
    void unmap() { readback->Unmap(0, nullptr); }
    void release() {
        begin();
        for (U s = 0; s < 3; ++s) {
            require(!fxReleaseSlotD3D12(fx.get(), s, fence.Get(), serial), "Release failed");
            require(fxRecordSlotD3D12(fx.get(), s, cmd) == -1, "Released slot recorded");
        }
        check(cmd->Close());
    }
};
} // namespace sdr::stress
