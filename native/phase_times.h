#pragma once
#include "frayxel_rt.h"

namespace fxphase {
enum class Stage { Batch, Estimate, Compose };

// Reuse the dense output layout for a batch of count images. Exact uniform
// requests take the original path, including its separately rounded weights.
template <class Input>
bool prepare(const Input *in, const FxRtPhases *phases, Input &batch, const float *&times) {
    if (!in || in->structSize < sizeof(Input) || in->multiplier || in->outputMask ||
        !phases || phases->count > FX_MAX_OUTPUTS) return false;
    const auto n = phases->count;
    bool uniform = true;
    float prev = 0;
    for (uint32_t i = 0; i < n; ++i) {
        float t = phases->times[i];
        if (!(t > prev && t < 1)) return false; // also rejects NaN and infinity
        uniform &= t == float(i + 1) / (n + 1);
        prev = t;
    }
    batch = *in;
    batch.multiplier = n ? n + 1 : 2;
    batch.outputMask = (1u << n) - 1;
    times = uniform ? nullptr : phases->times;
    return true;
}

template <class Input>
bool compose(const Input *in, const FxRtPhases *phases, Input &batch, const float *&times) {
    if (!in || in->structSize < sizeof(Input) || in->current || in->timestampNs) return false;
    if (phases) return phases->count && prepare(in, phases, batch, times);
    times = nullptr;
    batch = *in;
    return in->outputMask != 0;
}

// The trajectory solver divides by distance to the endpoint. Guard against
// denormals flushing to zero on the GPU, far below subpixel precision.
inline void set(float *weights, const float *times, uint32_t first, uint32_t second) {
    auto write = [](float *dst, float t) {
        dst[0] = t < 1.e-8f ? 1.e-8f : t;
        dst[1] = 1.0f - t;
    };
    write(weights + 121, times[first]);
    write(weights, times[second]);
}
} // namespace fxphase
