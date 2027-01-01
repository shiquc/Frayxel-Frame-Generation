#include "../samples/realtime_native/host.h"
#include <array>
#include "hdr_row.h"
#include "hdr_motion.h"
#include "hud_strokes.h"
#include "phase_cases.h"
#ifdef SAMPLE_VULKAN
static constexpr auto recordTimes = fxRecordPhasesVulkan;
static constexpr auto recordFlow = fxRecordFlowVulkan;
static constexpr auto recordCompose = fxRecordComposeVulkan;
#else
static constexpr auto recordTimes = fxRecordPhasesD3D12;
static constexpr auto recordFlow = fxRecordFlowD3D12;
static constexpr auto recordCompose = fxRecordComposeD3D12;
#endif
#include <algorithm>
#include <utility>

using Pixels = std::vector<U>;
using Batch = std::array<Pixels, FX_MAX_OUTPUTS>;
static void require(bool ok, const char *message) {
    if (!ok) throw std::runtime_error(message);
}
static void ok(int rc, Api &api) {
    if (rc != FXRT_OK) throw std::runtime_error(std::string(api.lastError()) + " status=" + std::to_string(rc));
}

struct Test : Host {
    Api api{sizeof(api)};
    Stream *stream = nullptr;
    bool timed = false;
    ~Test() {
        if (stream) api.destroy(stream);
    }
    void start(U variant = FXRT_STANDARD, uint64_t limit = 0, bool wide = false, U options = 0) {
        if (stream) api.destroy(stream);
        stream = nullptr;
        FxRtConfig c{sizeof(c)};
        c.options = FXRT_TIMING | options;
        if (wide) c.options |= FXRT_WIDE_MOTION;
        c.shaderVariant = variant;
        if (variant == FXRT_PERFORMANCE) c.options |= FXRT_HALF_FLOW;
        ok(create(api, c, &stream, limit), api);
    }
    void init(U adapter) {
        open(adapter);
        Api shortTable{sizeof(api) - 1};
        require(direct(FXRT_ABI_V2, &shortTable) == FXRT_INVALID && direct(0x00010000u, &api) == FXRT_ABI_MISMATCH,
                "Bad ABI accepted");
        ok(direct(FXRT_ABI_V2, &api), api);
        FxRtCaps info{sizeof(info)};
        ok(caps(api, &info), api);
        require(info.maxFlowMultiplier == 6 && (info.flags & FXRT_CAP_SELECT) && !info.maxModelMultiplier,
                "caps");
        require((info.flags & FXRT_CAP_SCRGB) && (info.flags & FXRT_CAP_HDR10_PQ), "HDR caps");
        FxRtConfig bad{sizeof(bad)};
        bad.options = FXRT_SCRGB | FXRT_HDR10_PQ;
        require(create(api, bad, &stream, 0) == FXRT_INVALID && !stream, "ambiguous HDR accepted");
        require(info.flags & FXRT_CAP_CACHED_FLOW, "cached flow capability");
        require(info.flags & FXRT_CAP_PHASES, "phase capability");
        require(info.flags & FXRT_CAP_BALANCED, "Missing balanced support");
#ifndef SAMPLE_VULKAN
        require(info.flags & FXRT_CAP_TYPED_VIEWS, "Missing typed views");
#endif
        timed = (info.flags & FXRT_CAP_TIMING) != 0;
        testBgra(info.flags);
        start();
        U flags;
        for (auto f : {rgba, rgb10, bgra}) {
            ok(api.queryFormat(stream, f, &flags), api);
            require(flags == U(f == bgra ? FX_SDR_INPUT : FX_SDR_INPUT | FX_SDR_OUTPUT), "format");
        }
        ok(api.queryFormat(stream, 0, &flags), api);
        require(!flags, "unknown format");
        resize(253, 141, rgba);
    }

    void testBgra(U capabilities) {
        FxRtConfig c{sizeof(c)};
        Stream *unused = nullptr;
#ifdef SAMPLE_VULKAN
        for (auto hdr : {FXRT_SCRGB, FXRT_HDR10_PQ}) {
            c.options = FXRT_BGRA_OUTPUT | hdr;
            require(create(api, c, &unused, 0) == FXRT_INVALID && !unused, "HDR accepted BGRA output");
        }
#else
        require(!(capabilities & FXRT_CAP_BGRA_OUTPUT), "D3D12 advertised Vulkan BGRA output");
#endif
        if (!(capabilities & FXRT_CAP_BGRA_OUTPUT)) {
            c.options = FXRT_BGRA_OUTPUT;
            require(create(api, c, &unused, 0) == FXRT_UNSUPPORTED && !unused, "Unsupported BGRA output accepted");
            return;
        }
#ifdef SAMPLE_VULKAN
        // Same BGRA inputs. Compare actual storage writes with the default RGBA path.
        for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) {
            auto render = [&](bool directOutput) {
                start(variant, 0, false, directOutput ? FXRT_BGRA_OUTPUT : 0);
                U flags = 0;
                ok(api.queryFormat(stream, bgra, &flags), api);
                require(flags == U(FX_SDR_INPUT | (directOutput ? FX_SDR_OUTPUT : 0)), "BGRA format flags");
                resize(253, 141, bgra, directOutput);
                frame(0, 1, 6, 0);
                auto fixed = frame(1, 2, 6, 31);
                FxRtPhases custom{3, {0.22f, 0.44f, 0.81f}};
                auto phases = frame(2, 3, 4, 7, 0, false, fillRow, &custom);
                return std::make_pair(std::move(fixed), std::move(phases));
            };
            auto expected = render(false);
            auto actual = render(true);
            for (auto *batch : {&expected.first, &expected.second})
                for (auto &pixels : *batch)
                    for (U &p : pixels)
                        p = (p & 0xff00ff00u) | ((p & 255u) << 16) | ((p >> 16) & 255u);
            compare(actual.first, expected.first, 31);
            compare(actual.second, expected.second, 7);
            // An enabled stream must still accept ordinary SDR format changes.
            resize(253, 141, rgba);
            frame(0, 4, 2, 0);
            auto rgbaResult = frame(4, 5, 2, 1);
            start(variant);
            frame(0, 4, 2, 0);
            compare(rgbaResult, frame(4, 5, 2, 1), 1);
        }
        std::cout << "BGRA direct output parity passed\n";
#endif
    }

    // Read back every selected pixel, with no wait in the library.
    Batch finish(U mask, int slot = -1) {
        Batch result;
#ifdef SAMPLE_VULKAN
        VkBuffer readback{};
        VkDeviceMemory mem{};
        U bytes = w * h * bpp;
        if (mask) {
            buffer(readback, mem, bytes * FX_MAX_OUTPUTS, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
            for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
                if (mask & (1u << j)) {
                    VkBufferImageCopy copy{};
                    copy.bufferOffset = j * bytes;
                    copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
                    copy.imageExtent = {w, h, 1};
                    barrier(j + 2, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, compute,
                            transfer, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT);
                    vkCmdCopyImageToBuffer(cmd, image[j + 2], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, readback, 1,
                                           &copy);
                }
            VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
            b.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
            b.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
            vkCmdPipelineBarrier(cmd, transfer, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &b, 0, nullptr, 0, nullptr);
        }
#else
        auto readback = buffer(d.Get(), FX_MAX_OUTPUTS * pitch * h, true);
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
            if (mask & (1u << j)) {
                auto *out = image[j + 2].Get();
                D3D12_TEXTURE_COPY_LOCATION dst{readback.Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
                dst.PlacedFootprint = {j * pitch * h, {out->GetDesc().Format, w, h, 1, pitch}};
                D3D12_TEXTURE_COPY_LOCATION src{out};
                transition(cmd.Get(), out, D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                           D3D12_RESOURCE_STATE_COPY_SOURCE);
                cmd->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
                transition(cmd.Get(), out, D3D12_RESOURCE_STATE_COPY_SOURCE,
                           D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            }
#endif
        submit(slot < 0 ? 0 : slot);
        int status = slot < 0 ? 0 : commit(api, stream, slot);
        wait();
        ok(status, api);
        if (slot >= 0) {
            auto again = input(100, 2, 1);
            again.slot = slot;
            FxRtResult r{sizeof(r)};
            require(api.record(stream, &again, &r) == FXRT_NOT_READY &&
                        api.cancel(stream, slot) == FXRT_INVALID,
                    "Committed slot reused or cancelled");
            ok(api.retire(stream, slot), api);
        }
        if (!mask) return result;
        void *ptr;
#ifdef SAMPLE_VULKAN
        check(vkMapMemory(d, mem, 0, VK_WHOLE_SIZE, 0, &ptr));
        U pitch = w * bpp;
#else
        check(readback->Map(0, nullptr, &ptr));
#endif
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
            if (mask & (1u << j)) {
                result[j].resize(w * h * bpp / 4);
                for (U y = 0; y < h; ++y)
                    std::memcpy(result[j].data() + y * w * bpp / 4,
                                static_cast<uint8_t *>(ptr) + (j * h + y) * pitch, w * bpp);
            }
#ifdef SAMPLE_VULKAN
        vkUnmapMemory(d, mem);
        vkDestroyBuffer(d, readback, nullptr);
        vkFreeMemory(d, mem, nullptr);
#else
        readback->Unmap(0, nullptr);
#endif
        return result;
    }

    Batch baseline(U a, U b, U rate) {
        begin();
        fill(a, 1);
        fill(b);
        auto in = input(b, rate, (1u << (rate - 1)) - 1);
#ifdef SAMPLE_VULKAN
        std::unique_ptr<FxVulkan, decltype(&fxDestroyVulkan)> pair(
            fxCreateVulkan(gpu, d, w, h, format, image[1], image[0], rate, in.outputs, rate - 1, nullptr),
            fxDestroyVulkan);
        require(pair && !fxRecordVulkan(pair.get(), cmd), fxErrorVulkan());
#else
        std::unique_ptr<FxD3D12, decltype(&fxDestroyD3D12)> pair(
            fxCreateD3D12(d.Get(), image[1].Get(), image[0].Get(), rate, in.outputs, rate - 1, nullptr),
            fxDestroyD3D12);
        require(pair && !fxRecordD3D12(pair.get(), cmd.Get()), fxErrorD3D12());
#endif
        return finish(in.outputMask);
    }
    Batch frame(U previous, U id, U rate, U mask, U flags = 0, bool cancel = false,
                decltype(&fillRow) writeRow = fillRow, const FxRtPhases *times = nullptr) {
        begin();
        fill(id, 0, writeRow);
        auto in = input(id, rate, mask);
        in.slot = id % 3;
        in.flags = flags;
        FxRtResult r{sizeof(r)};
        if (times) in.multiplier = in.outputMask = 0;
        int rc;
#ifndef SAMPLE_VULKAN
        if (format == DXGI_FORMAT_R8G8B8A8_TYPELESS) {
            require(api.record(stream, &in, &r) == FXRT_INVALID, "implicit typeless format");
            require(fxRecordViewsD3D12(stream, &in, rgb10, rgb10, times, &r) == FXRT_INVALID, "wrong family");
            require(fxRecordViewsD3D12(stream, &in, rgba, rgb10, times, &r) == FXRT_INVALID, "wrong UAV");
            rc = fxRecordViewsD3D12(stream, &in, rgba, rgba, times, &r);
        } else
#endif
            rc = times ? recordTimes(stream, &in, times, &r) : api.record(stream, &in, &r);
        if (rc < 0) ok(rc, api);
        require(rc == (!previous ? FXRT_WARMUP
                       : mask    ? FXRT_OK
                                 : FXRT_HISTORY_ONLY) &&
                    r.previousId == previous && r.currentId == id && r.validMask == (previous ? mask : 0),
                "frame status/IDs/mask");
        require(api.reset(stream) == FXRT_NOT_READY, "reset of staged slot");
        if (cancel) {
            discard();
            ok(api.cancel(stream, in.slot), api);
            return {};
        }
        auto batch = finish(r.validMask, in.slot);
        FxRtTiming t{sizeof(t)};
        int timing = api.pollTiming(stream, &t);
        if (!timed)
            require(timing == FXRT_UNSUPPORTED, "unexpected timing");
        else if (!r.validMask)
            require(timing == FXRT_NOT_READY, "spurious timing");
        else
            require(timing == 0 && t.currentId == id && t.previousId == previous && t.validMask == mask &&
                        t.flowMs >= 0 && t.fusionMs >= 0 && t.flowMs + t.fusionMs > 0,
                    "invalid timestamps");
        return batch;
    }
    void cached(U variant, decltype(&fillRow) row = fillRow, U options = 0) {
        start(variant, 0, false, options);
        auto reference = [&](U rate, const FxRtPhases *ph) {
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, row);
            auto result = frame(1, 2, rate, (1u << (rate-1))-1, 0, false, row, ph);
            if (row == hdrMotion::row)
                for (U i = 0; i < rate - 1; ++i)
                    require(hdrMotion::inRange(result[i].data(), w*h, format == float16),
                            "moving HDR output out of range");
            return result;
        };
        std::array<Batch, 7> fixed;
        for (U n = 2; n <= 6; ++n) fixed[n] = reference(n, nullptr);
        auto custom = reference(6, &phaseCases[4]);

        start(variant, 0, false, options);
        FxRtResult r{sizeof(r)};
        FxRtTiming t{sizeof(t)};
        auto flow = [&](U id, bool cancel = false) {
            begin();
            fill(id, 0, row);
            auto in = input(id, 0, 0);
            int rc = recordFlow(stream, &in, &r);
            require(rc == (id == 1 ? FXRT_WARMUP : FXRT_OK) && !r.validMask &&
                    r.previousId == id-1 && r.currentId == id, "flow result");
            if (cancel) {
                discard();
                ok(api.cancel(stream, in.slot), api);
                return;
            }
            if (id == 2) {
                // Leave the producer submitted while recording a consumer on a
                // different slot. Wait only to reuse the host command allocator.
                submit(in.slot);
                ok(commit(api, stream, in.slot), api);
                wait();
                return;
            }
            finish(0, in.slot);
            if (timed && id != 1) {
                ok(api.pollTiming(stream, &t), api);
                require(!t.validMask && !t.fusionMs && t.flowMs > 0, "flow timestamps");
            }
        };
        auto compose = [&](U rate, U mask, U slot, const FxRtPhases *ph = nullptr,
                           int expected = FXRT_OK, bool cancel = false) {
            begin();
            fill(9, 0, row); // overwrite the original host texture
            auto in = input(2, rate, mask);
            in.current = {};
            in.timestampNs = 0;
            in.slot = slot;
            if (ph) in.multiplier = in.outputMask = 0;
            int rc = recordCompose(stream, &in, ph, &r);
            if (expected != FXRT_OK) {
                require(rc == expected && !r.validMask, "invalid composition accepted");
                discard();
                return Batch{};
            }
            ok(rc, api);
            require(r.validMask == mask && r.previousId == 1 && r.currentId == 2, "cached pair");
            if (cancel) {
                discard();
                ok(api.cancel(stream, slot), api);
                return Batch{};
            }
            auto outputs = finish(mask, slot);
            if (timed) {
                ok(api.pollTiming(stream, &t), api);
                require(t.validMask == mask && !t.flowMs && t.fusionMs > 0, "composition timestamps");
            }
            return outputs;
        };
        flow(1);
        compose(2, 1, 1, nullptr, FXRT_NOT_READY);
        flow(2);
        auto bytes = api.imageBytes(stream);
        require(compose(2, 1, 1) == fixed[2], "composition before producer retire");
        ok(api.retire(stream, 0), api);
        if (timed) {
            ok(api.pollTiming(stream, &t), api);
            require(!t.validMask && !t.fusionMs && t.flowMs > 0, "producer timing");
        }
        compose(2, 1, 0, &invalidCases[0], FXRT_INVALID);
        compose(2, 1, 1, nullptr, FXRT_OK, true);
        flow(3, true);
        for (U n = 2; n <= 6; ++n) {
            U mask = (1u << (n-1))-1;
            require(compose(n, mask, n%3) == fixed[n], "cached fixed mismatch");
        }
        for (U i : {3u, 0u, 4u, 2u, 1u}) {
            FxRtPhases ph{1, {phaseCases[4].times[i]}};
            require(compose(2, 1, i%3, &ph)[0] == custom[i], "on-demand mismatch");
            require(compose(6, 1u << i, i%3)[i] == fixed[6][i], "cached sparse mismatch");
        }
        require(compose(6, 31, 2, &phaseCases[4]) == custom, "cached custom mismatch");
        require(bytes == api.imageBytes(stream), "composition allocated scratch images");
        flow(3);
        compose(2, 1, 0, nullptr, FXRT_INVALID);
        frame(3, 4, 2, 0, 0, false, row);
        compose(2, 1, 0, nullptr, FXRT_NOT_READY);
        flow(5);
        ok(api.reset(stream), api);
        compose(2, 1, 0, nullptr, FXRT_NOT_READY);

        // A resize that exceeds the exact image budget cannot evict the
        // committed pair. Reuse it after returning to the original format.
        start(variant, bytes, false, options);
        flow(1);
        flow(2);
        ok(api.retire(stream, 0), api);
        if (timed) ok(api.pollTiming(stream, &t), api);
        U oldWidth = w;
        resize(oldWidth + 8, h, format);
        begin();
        fill(3, 0, row);
        auto other = input(3, 0, 0);
        require(recordFlow(stream, &other, &r) == FXRT_FAILED, "resize exceeded budget");
        discard();
        resize(oldWidth, h, format);
        require(compose(2, 1, 0) == fixed[2], "lost cache on allocation failure");
        flow(3); // the next pair must also fit the original budget
    }
    void fixedStrokes() {
        resize(hud::width, hud::height, rgba);
        for (auto variant : {FXRT_STANDARD, FXRT_BALANCED}) {
            start(variant);
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, hud::row);
            auto result = frame(1, 2, 2, 1, 0, false, hud::row);
            require(hud::preserved(result[0].data(), w * 4), "fixed HUD strokes lost");
        }
    }
    void phases() {
        resize(253, 141, rgba);
        auto cut = [](U *dst, U width, U, U id, U, bool) {
            std::fill_n(dst, width, id == 1 ? 0xff000000u : 0xffffffffu);
        };
        for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) {
            start(variant);
            FxRtPhases empty{};
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, fillRow, &empty);
            begin();
            auto in = input(2, 2, 1);
            in.multiplier = in.outputMask = 0;
            FxRtResult r{sizeof(r)};
            for (const auto &bad : invalidCases)
                require(recordTimes(stream, &in, &bad, &r) == FXRT_INVALID && !r.validMask, "bad phase accepted");
            discard();
            frame(1, 2, 2, 1, 0, true, fillRow, &phaseCases[0]);
            auto fixed = frame(1, 2, 6, 31);
            const auto bytes = api.imageBytes(stream);
            auto flat = [](U *dst, U width, U, U id, U, bool) {
                std::fill_n(dst, width, id == 1 ? 0xff646464u : 0xff7d7d7du);
            };
            FxRtPhases edges{2, {0.000001f, 0.999999f}};
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, flat);
            auto limits = frame(1, 2, 2, 3, 0, false, flat, &edges);
            require(limits[0] == Pixels(w*h, 0xff646464u) && limits[1] == Pixels(w*h, 0xff7d7d7du),
                    "endpoint color leak");
            for (const auto &ph : phaseCases) {
                U mask = (1u << ph.count) - 1;
                auto run = [&](const FxRtPhases &times, decltype(&fillRow) row) {
                    frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, row);
                    return frame(1, 2, 2, (1u << times.count)-1, 0, false, row, &times);
                };
                auto endpoints = run(ph, cut);
                auto all = run(ph, fillRow);
                for (U i = 0; i < ph.count; ++i) {
                    require(endpoints[i] == Pixels(w*h, ph.times[i] <= 0.5f ? 0xff000000u : 0xffffffffu),
                            "wrong endpoint on arbitrary cut");
                    FxRtPhases single{1, {ph.times[i]}};
                    require(run(single, fillRow)[0] == all[i], "paired and single phases differ");
                }
                FxRtPhases uniform{ph.count};
                for (U i = 0; i < ph.count; ++i) uniform.times[i] = float(i+1)/(ph.count+1);
                auto same = run(uniform, fillRow);
                frame(0, 1, 2, 0, FXRT_RESET_BEFORE);
                compare(frame(1, 2, ph.count+1, mask), same, mask);
            }
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE);
            compare(frame(1, 2, 6, 31), fixed, 31);
            require(api.imageBytes(stream) == bytes, "custom times grew scratch images");
        }
    }
    void hdr() {
        for (bool fp16 : {false, true}) for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) {
            start(variant, 0, false, fp16 ? FXRT_SCRGB : FXRT_HDR10_PQ);
            U flags;
            ok(api.queryFormat(stream, fp16 ? rgb10 : float16, &flags), api);
            require(!flags, "HDR mismatch");
            auto fmt = fp16 ? float16 : rgb10;
            ok(api.queryFormat(stream, fmt, &flags), api);
            require(flags == (FX_FORMAT_INPUT | FX_FORMAT_OUTPUT), "HDR format");
            resize(129, 73, fmt);
            auto batch = [&](U mask) {
                frame(0, 1, 6, 0, FXRT_RESET_BEFORE, false, hdrRow);
                return frame(1, 2, 6, mask, 0, false, hdrRow);
            };
            auto all = batch(31);
            Pixels expected(w * h * bpp / 4);
            hdrRow(expected.data(), w*h, 0, 3, bpp, fp16);
            require(all[2] == expected, "HDR midpoint");
            auto &ph = phaseCases[4];
            frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, hdrRow);
            auto custom = frame(1, 2, 2, 31, 0, false, hdrRow, &ph);
            for (U j = 1; j < ph.count; ++j)
                require(custom[j][fp16] > custom[j-1][fp16], "HDR times out of order");
            for (U mask : {1u, 10u, 16u, 21u}) {
                auto sparse = batch(mask);
                for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
                    if (mask & (1u << j)) require(sparse[j] == all[j], "HDR sparse mismatch");
            }
        }
    }
    void cuts() {
        // Endpoints have distinct spatial detail so a stale, blended or
        // incorrectly mirrored result fails even on a single selected phase.
        auto row = [](U *dst, U width, U y, U id, U, bool) {
            for (U x = 0; x < width; ++x) {
                U value = ((x + y + id) % 32) + (id % 2 ? 0 : 200);
                dst[x] = 0xff000000u | (value * 0x010101u);
            }
        };
        frame(0, 1, 2, 0, FXRT_RESET_BEFORE, false, row);
        U id = 1;
        for (auto [rate, mask] : {std::pair{4u, 7u}, {3u, 2u}, {2u, 1u}, {4u, 3u}, {4u, 4u},
                                  {5u, 15u}, {6u, 31u}, {6u, 10u}, {5u, 4u}}) {
            auto batch = frame(id, id + 1, rate, mask, 0, false, row);
            for (U j = 0; j < rate - 1; ++j) {
                if (!(mask & (1u << j))) continue;
                Pixels expected(w * h);
                U source = 2 * (j + 1) <= rate ? id : id + 1;
                for (U y = 0; y < h; ++y) row(expected.data() + y * w, w, y, source, 4, false);
                require(batch[j] == expected, "Wrong endpoint on a scene cut");
            }
            ++id;
        }
    }
    static void compare(const Batch &actual, const Batch &expected, U mask) {
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
            if (mask & (1u << j)) {
                if (actual[j].empty() || actual[j] != expected[j]) {
                    auto index = std::mismatch(actual[j].begin(), actual[j].end(), expected[j].begin()).first -
                                 actual[j].begin();
                    std::cerr << "mask=" << mask << " slot=" << j << " size=" << actual[j].size()
                              << " pixel=" << index << " got=" << std::hex << actual[j].at(index)
                              << " expected=" << expected[j].at(index) << std::dec << '\n';
                    throw std::runtime_error("Pixel mismatch");
                }
                require(*std::min_element(actual[j].begin(), actual[j].end()) !=
                            *std::max_element(actual[j].begin(), actual[j].end()),
                        "Empty output");
            }
    }
    void delayedFence() {
        // Submit the history copy now, but place its completion marker later.
        // The other slots may progress before that marker is signalled.
        start();
        begin();
        fill(1);
        auto in = input(1, 2, 0);
        FxRtResult r{sizeof(r)};
        require(api.record(stream, &in, &r) == FXRT_WARMUP, "initial warmup");
        submit(1);
#ifdef SAMPLE_VULKAN
        // Earlier readback tests may have signalled this idle fence.
        check(vkResetFences(d, 1, &fence[0]));
        ok(api.submitted(stream, 0, fence[0]), api);
#else
        ComPtr<ID3D12Fence> delayed;
        check(d->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&delayed)));
        ok(api.submitted(stream, 0, delayed.Get(), 1), api);
#endif
        wait();
        require(api.retire(stream, 0) == FXRT_NOT_READY, "unsignaled fence accepted");
        auto before = api.imageBytes(stream);
        // Preserve the old input while replacing all host images.
#ifdef SAMPLE_VULKAN
        VkImage old = image[0];
        image[0] = {};
        VkDeviceMemory oldMem = memory[0];
        memory[0] = {};
#else
        auto old = image[0];
#endif
        resize(255, 139, rgba);
        frame(0, 2, 2, 0);
        auto overlap = api.imageBytes(stream);
        require(overlap > before && api.retire(stream, 0) == FXRT_NOT_READY, "old history released early");
#ifdef SAMPLE_VULKAN
        check(vkQueueSubmit(queue, 0, nullptr, fence[0]));
        check(vkWaitForFences(d, 1, &fence[0], VK_TRUE, 30000000000ull));
#else
        check(queue->Signal(delayed.Get(), 1));
        check(delayed->SetEventOnCompletion(1, nullptr));
#endif
        ok(api.retire(stream, 0), api);
        require(api.imageBytes(stream) == overlap - before, "stale history retained");
#ifdef SAMPLE_VULKAN
        vkDestroyImage(d, old, nullptr);
        vkFreeMemory(d, oldMem, nullptr);
#endif
    }
    void run() {
        FxRtConfig bad{sizeof(bad)};
        Stream* unused = nullptr;
        bad.shaderVariant = FXRT_BALANCED;
        bad.options = FXRT_HALF_FLOW;
        require(create(api, bad, &unused, 0) == FXRT_UNSUPPORTED && !unused, "balanced half flow accepted");
        bad.options = 0;
        bad.lumaMode = FX_LUMA_MIXED;
        require(create(api, bad, &unused, 0) == FXRT_UNSUPPORTED && !unused, "balanced luma override accepted");
        delayedFence();
#ifndef SAMPLE_VULKAN
        start();
        resize(251, 143, rgba);
        frame(0, 1, 4, 7);
        auto typed = frame(1, 2, 4, 7);
        FxRtPhases custom{2, {0.25f, 0.6f}};
        auto phaseRef = frame(2, 3, 3, 3, 0, false, fillRow, &custom);
        start();
        resize(251, 143, DXGI_FORMAT_R8G8B8A8_TYPELESS);
        frame(0, 1, 4, 7);
        compare(frame(1, 2, 4, 7), typed, 7);
        compare(frame(2, 3, 3, 3, 0, false, fillRow, &custom), phaseRef, 3);
        resize(251, 143, rgba);
#endif
        start(FXRT_STANDARD, 1);
        begin();
        auto in = input(1, 2, 1);
        FxRtResult r{sizeof(r)};
        require(api.record(stream, &in, &r) == FXRT_FAILED && !api.imageBytes(stream), "budget");
        discard();
        start();
        frame(0, 1, 2, 1);
        auto bytes = api.imageBytes(stream);
        require(bytes > 0, "history missing");
        begin();
        in = input(2, 4, 7);
        in.outputs[2] = in.outputs[0];
        require(api.record(stream, &in, &r) == FXRT_INVALID, "alias");
        in = input(2, 6, 31);
        in.outputs[4] = in.outputs[0];
        require(api.record(stream, &in, &r) == FXRT_INVALID, "fifth alias");
        in = input(2, 6, 32);
        require(api.record(stream, &in, &r) == FXRT_INVALID, "sixth slot");
        in = input(2, 7, 0);
        require(api.record(stream, &in, &r) == FXRT_INVALID, "rate");
        in = input(2, 2, 3);
        require(api.record(stream, &in, &r) == FXRT_INVALID, "mask");
        discard();
        frame(1, 2, 4, 5, 0, true);
        auto a = frame(1, 3, 2, 1);
        compare(a, baseline(1, 3, 2), 1);
        auto b = frame(3, 4, 4, 7);
        compare(b, baseline(3, 4, 4), 7);
        frame(4, 5, 2, 0);
        auto c = frame(5, 6, 3, 2);
        compare(c, baseline(5, 6, 3), 2);
        auto e = frame(6, 7, 4, 3);
        compare(e, baseline(6, 7, 4), 3);
        frame(0, 8, 2, 1, FXRT_RESET_BEFORE);
        frame(0, 7, 2, 1);
        ok(api.reset(stream), api);
        frame(0, 9, 2, 0);
        resize(319, 179, rgb10);
        frame(0, 10, 4, 7);
        auto rgb = frame(10, 11, 4, 5);
        compare(rgb, baseline(10, 11, 4), 5);
        resize(319, 179, bgra);
        frame(0, 12, 3, 3);
        auto bg = frame(12, 13, 3, 3);
        compare(bg, baseline(12, 13, 3), 3);
        for (auto f : {unorm16, float16}) {
            U flags = 0;
            ok(api.queryFormat(stream, f, &flags), api);
            if (flags != (FX_SDR_INPUT | FX_SDR_OUTPUT)) {
                std::cout << "Skipping unsupported format " << f << '\n';
                continue;
            }
            resize(181, 99, f);
            frame(0, 14, 2, 1);
            auto high = frame(14, 15, 2, 1);
            compare(high, baseline(14, 15, 2), 1);
        }
        start(FXRT_PERFORMANCE);
        for (U height : {39u, 40u, 78u, 79u, 80u, 159u, 78u}) {
            resize(321, height, rgba);
            frame(0, 1, 4, 0, FXRT_RESET_BEFORE);
            auto full = frame(1, 2, 4, 7);
            frame(0, 1, 4, 0, FXRT_RESET_BEFORE);
            compare(frame(1, 2, 4, 5), full, 5);
        }
        resize(813, 183, rgba);
        for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) {
            start(variant);
            cuts();
            for (U rate : {3u, 4u, 5u, 6u}) {
                frame(0, 1, rate, 0, FXRT_RESET_BEFORE);
                auto all = frame(1, 2, rate, (1u << (rate - 1)) - 1);
                const U full = (1u << (rate - 1)) - 1;
                if (variant == FXRT_STANDARD) compare(all, baseline(1, 2, rate), full);
                for (U mask = 1; mask < full; ++mask) {
                    frame(0, 1, rate, 0, FXRT_RESET_BEFORE);
                    compare(frame(1, 2, rate, mask), all, mask);
                }
            }
        }
        // Odd dimensions leave inactive lanes in the last coarse group.
        // Compare automatic and explicit selection, including a sparse slot.
        resize(1281, 721, rgba);
        start();
        frame(0, 1, 3, 0, FXRT_RESET_BEFORE);
        auto automatic = frame(1, 2, 3, 3);
        compare(automatic, baseline(1, 2, 3), 3);
        start(FXRT_STANDARD, 0, true);
        frame(0, 1, 3, 0, FXRT_RESET_BEFORE);
        auto manual = frame(1, 2, 3, 2);
#ifdef FX_AUTO_PAN
        compare(manual, automatic, 2);
#endif
        cuts();
        std::cout << "Realtime parity passed; timing=" << timed << " image bytes=" << api.imageBytes(stream)
                  << '\n';
    }
};
int main(int argc, char **argv) try {
    Test t;
    t.init(argc > 1 ? std::stoul(argv[1]) : 0);
    t.run();
    t.hdr();
    t.fixedStrokes();
    t.phases();
    for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) t.cached(variant);
    for (auto variant : {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}) {
        t.resize(hdrMotion::width, hdrMotion::height, t.rgb10);
        t.cached(variant, hdrMotion::row, FXRT_HDR10_PQ);
        t.resize(hdrMotion::width, hdrMotion::height, t.float16);
        t.cached(variant, hdrMotion::row, FXRT_SCRGB);
    }
    t.resize(129, 73, t.rgb10);
    t.cached(FXRT_STANDARD, hdrRow, FXRT_HDR10_PQ);
    t.resize(129, 73, t.float16);
    t.cached(FXRT_PERFORMANCE, hdrRow, FXRT_SCRGB);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
