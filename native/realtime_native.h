#pragma once
#include "frayxel_rt.h"
#include "dispatch_graph.h"
#include "scratch.h"
#include <memory>
#include <cstdio>

namespace rt {
using namespace sdr;
inline thread_local char diagnostic[512];
inline int32_t fail(int32_t status, const char *message) {
    std::snprintf(diagnostic, sizeof diagnostic, "%s", message);
    return status;
}
struct DeviceLost : std::runtime_error {
    using std::runtime_error::runtime_error;
};
inline int32_t exception() noexcept {
    try {
        throw;
    } catch (const DeviceLost &e) {
        return fail(FXRT_DEVICE_LOST, e.what());
    } catch (const std::invalid_argument &e) {
        return fail(FXRT_INVALID, e.what());
    } catch (const std::exception &e) {
        return fail(FXRT_FAILED, e.what());
    } catch (...) {
        return fail(FXRT_FAILED, "Native stream failure");
    }
}
template <class T> bool fits(const T *p) {
    return p && p->structSize >= sizeof(T);
}

inline int32_t configure(const FxRtConfig *c, Variants &v) {
    if (!fits(c) || c->shaderVariant > FXRT_BALANCED || c->algorithm > FXRT_MODEL_2X)
        return fail(FXRT_INVALID, "Invalid realtime configuration");
    constexpr U hdr = FXRT_SCRGB | FXRT_HDR10_PQ;
    if ((c->options & hdr) == hdr) return fail(FXRT_INVALID, "Select only one HDR encoding");
    if ((c->options & FXRT_BGRA_OUTPUT) && (c->options & hdr))
        return fail(FXRT_INVALID, "BGRA output is SDR only");
    if (c->algorithm != FXRT_FLOW || c->lumaMode ||
        (c->shaderVariant == FXRT_BALANCED && (c->options & FXRT_HALF_FLOW)) ||
        (c->options & ~(FXRT_HALF_FLOW | FXRT_WIDE_MOTION | FXRT_TIMING | FXRT_BGRA_OUTPUT | hdr)))
        return fail(FXRT_UNSUPPORTED, "Unsupported native stream configuration");
    if (c->weights || c->weightCount) return fail(FXRT_INVALID, "Flow takes no weights");
    v = {true, c->shaderVariant == FXRT_PERFORMANCE, !!(c->options & FXRT_HALF_FLOW),
         !!(c->options & FXRT_WIDE_MOTION)};
    v.bgraOutput = !!(c->options & FXRT_BGRA_OUTPUT);
    if (c->options & FXRT_SCRGB) v.color = FX_COLOR_SCRGB;
    if (c->options & FXRT_HDR10_PQ) v.color = FX_COLOR_HDR10_PQ;
    v.compactLuma = v.color == FX_COLOR_SDR &&
                    (c->shaderVariant == FXRT_BALANCED || (v.performance && v.half));
    return FXRT_OK;
}

struct History {
    Image desc{};
    uint64_t bytes = 0;
};

// One ordered queue permits reading then overwriting the same history image.
// A resize allocates a new image. Each submitted slot pins the exact generation
// used by its commands, independently of the currently committed frame.
template <class Backend> struct Stream {
    using Input = typename Backend::Input;
    using Snapshot = std::shared_ptr<typename Backend::Snapshot>;
    struct Frame {
        Snapshot snapshot;
        FxRtResult result{};
        uint64_t timestamp = 0;
    };
    Snapshot history;
    std::array<Frame, FXRT_SLOT_COUNT> frames;
    U staged = FXRT_SLOT_COUNT;
    bool valid = false, timed = false;
    uint64_t id = 0, timestamp = 0, budget = 0;
    std::array<FxRtTiming, 8> samples{};
    U head = 0, count = 0;
    Backend gpu; // destroy views before snapshots

    template <class... Args> explicit Stream(Args... args) : gpu(args...) {}
    uint64_t bytes() const {
        uint64_t total = usage(&gpu.fx) + (history ? history->bytes : 0);
        for (U i = 0; i < frames.size(); ++i) {
            auto &p = frames[i].snapshot;
            if (!p || p == history) continue;
            U j = 0;
            while (j < i && frames[j].snapshot != p)
                ++j;
            if (j == i) total += p->bytes;
        }
        return total;
    }
    void release(U i) {
        gpu.unbind(i);
        frames[i] = {};
    }
    void commit(U i) {
        auto &f = frames[i];
        history = f.snapshot;
        id = f.result.currentId;
        timestamp = f.timestamp;
        valid = true;
        staged = FXRT_SLOT_COUNT;
    }
};

template <class S> struct Api {
    using Input = typename S::Input;
    static uint64_t bytes(S *s) { return s ? s->bytes() : 0; }
    static int32_t query(S *s, U format, U *flags) try {
        if (flags) *flags = 0;
        if (!s || !flags) return fail(FXRT_INVALID, "Expected stream and format flags");
        *flags = s->gpu.support(format);
        return FXRT_OK;
    } catch (...) {
        return exception();
    }

    static int32_t record(S *s, const Input *in, FxRtResult *out) {
        return recordBatch(s, in, out, nullptr);
    }

    static int32_t recordPhases(S *s, const Input *in, const FxRtPhases *phases, FxRtResult *out) {
        if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult");
        *out = {sizeof(*out)};
        Input batch;
        const float *times;
        if (!fxphase::prepare(in, phases, batch, times))
            return fail(FXRT_INVALID, "Expected zero multiplier/mask and up to five increasing times in (0,1)");
        return recordBatch(s, &batch, out, times);
    }

    template<class... ViewFormats>
    static int32_t recordBatch(S *s, const Input *in, FxRtResult *out, const float *times,
                               ViewFormats... formats) try {
        if (!fits(out)) return fail(FXRT_INVALID, "Expected FxRtResult");
        *out = {sizeof(*out)};
        if (!s || !fits(in) || !in->commands || !in->current || in->slot >= FXRT_SLOT_COUNT ||
            in->multiplier < 2 || in->multiplier > FX_MAX_FLOW_MULTIPLIER || (in->flags & ~FXRT_RESET_BEFORE) ||
            in->outputMask >= (1u << (in->multiplier - 1)))
            return fail(FXRT_INVALID, "Invalid input, slot, flags, multiplier or output mask");
        U i = in->slot;
        if (s->staged != FXRT_SLOT_COUNT || s->frames[i].snapshot) return FXRT_NOT_READY;
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j) {
            auto dst = in->outputs[j];
            if (bool(dst) != bool(in->outputMask & (1u << j)) || dst == in->current)
                return fail(FXRT_INVALID, "Output mask or input alias");
            for (U k = 0; dst && k < j; ++k)
                if (dst == in->outputs[k]) return fail(FXRT_INVALID, "Aliased outputs");
        }
        auto &gpu = s->gpu;
        Image desc = gpu.validate(*in, formats...);
        auto snapshot = s->history;
        bool resize = !snapshot || snapshot->desc.w != desc.w || snapshot->desc.h != desc.h ||
                      snapshot->desc.format != desc.format;
        bool warm = !s->valid || resize || (in->flags & FXRT_RESET_BEFORE) ||
                    (in->timestampNs && s->timestamp && in->timestampNs <= s->timestamp);
        FxRtResult result{sizeof(*out), warm ? 0u : in->outputMask, warm ? 0 : s->id, in->frameId};
        // Idle slots no longer need an incompatible layout. Never touch
        // submitted work, even during a resolution/format change.
        for (U j = 0; j < FXRT_SLOT_COUNT; ++j) {
            auto &slot = gpu.fx.slots[j];
            if (slot && !s->frames[j].snapshot &&
                (slot->graph.w != desc.w || slot->graph.h != desc.h || slot->graph.input != desc.format))
                slot.reset();
        }
        uint64_t available = s->budget ? s->budget - s->bytes() : UINT64_MAX;
        if (resize) snapshot = gpu.allocate(desc, available);
        if (result.validMask) {
            // Generation only happens at unchanged resolution.
            gpu.fx.limit = s->budget ? usage(&gpu.fx) + available : 0;
            if (s->budget && !gpu.fx.limit) throw std::runtime_error("No scratch budget left");
            gpu.bind(*in, *snapshot, times);
        }
        // Nothing below this point allocates or can fail.
        gpu.encode(*in, *snapshot, result.validMask, s->timed);
        s->frames[i] = {snapshot, result, in->timestampNs};
        s->staged = i;
        *out = result;
        return warm ? FXRT_WARMUP : result.validMask ? FXRT_OK : FXRT_HISTORY_ONLY;
    } catch (...) {
        return exception();
    }

    static int32_t cancel(S *s, U i) {
        if (!s || i >= FXRT_SLOT_COUNT || i != s->staged)
            return fail(FXRT_INVALID, "No matching unsubmitted recording");
        s->release(i);
        s->staged = FXRT_SLOT_COUNT;
        return FXRT_OK;
    }
    static int32_t retire(S *s, U i) try {
        if (!s || i >= FXRT_SLOT_COUNT || i == s->staged || !s->frames[i].snapshot)
            return fail(FXRT_INVALID, "No matching submission");
        if (!s->gpu.complete(i)) return FXRT_NOT_READY;
        auto &r = s->frames[i].result;
        if (s->timed && r.validMask && s->count < s->samples.size()) {
            FxRtTiming t{sizeof(t), r.validMask, r.previousId, r.currentId};
            if (s->gpu.timing(i, t)) {
                s->samples[(s->head + s->count) % s->samples.size()] = t;
                ++s->count;
            }
        }
        s->release(i);
        return FXRT_OK;
    } catch (...) {
        return exception();
    }
    static int32_t poll(S *s, FxRtTiming *out) {
        if (!s || !fits(out)) return fail(FXRT_INVALID, "Expected stream and timing");
        *out = {sizeof(*out)};
        if (!s->timed) return fail(FXRT_UNSUPPORTED, "GPU timestamps unavailable or disabled");
        if (!s->count) return FXRT_NOT_READY;
        *out = s->samples[s->head];
        s->head = (s->head + 1) % s->samples.size();
        --s->count;
        return FXRT_OK;
    }
    static int32_t reset(S *s) {
        if (!s) return fail(FXRT_INVALID, "Expected stream");
        if (s->staged != FXRT_SLOT_COUNT) return FXRT_NOT_READY;
        s->valid = false;
        return FXRT_OK;
    }
    static void destroy(S *s) { delete s; }
    static const char *error() { return diagnostic; }
};
} // namespace rt
