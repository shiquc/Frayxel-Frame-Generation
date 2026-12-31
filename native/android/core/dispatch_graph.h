#pragma once
#include "sdr_formats.h"
#include "frayxel.h"
#include "phase_times.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <cmath>

#include <stdexcept>
#include <string>
#include <vector>

namespace sdr {
using U = uint32_t;

struct Image {
    U w, h;
    Format format;
};
struct Settings {
    U w, h, coarse, pure;
    float weights[124]{};
};
static_assert(sizeof(Settings) == 512);
struct Variants {
    bool realtime = false, performance = false, half = false, wide = false;
    U color = FX_COLOR_SDR;
    bool compactLuma = false;
    bool bgraOutput = false;
    bool accepts(Format f) const {
        return color == FX_COLOR_SDR || (color == FX_COLOR_SCRGB && f == Half) ||
               (color == FX_COLOR_HDR10_PQ && f == RGB10);
    }
};
struct Pass {
    const char *name;
    const char *entry;
    Settings data;
    U x, y;
    std::array<U, 4> inputs;
    U slot, output, mirror = 0, rate = 0;
    U halfLuma = 0, halfSource = 0;

    // Descriptor indices 0..3 map to u0, u1, u2, u4 respectively.
    U storage(U index) const {
        if (index == slot) return output;
        if (index == 1) return halfLuma;
        if (index == 2) return halfSource;
        return index == 3 ? mirror : 0;
    }
    template <class F> void forScratchWrites(F visit) const {
        if (slot == 2) return;
        visit(output);
        if (halfLuma) {
            visit(halfLuma);
            visit(halfSource);
        }
    }

    // A realtime graph owns all phase constants. Switching rates never
    // reallocates scratch or changes descriptors still used by the GPU.
    bool selected(U multiplier, U mask, U midpoint) const {
        if (!rate) return true;
        if (rate != multiplier || !(mask & (1u << (output - 2)))) return false;
        // Images 0 and 1 are inputs. Phase i writes image i+1.
        const U i = output - 1;
        if (2 * i == rate) return true;
        // A standalone 0.5 request uses the dedicated midpoint shader. On
        // Mali the generic timed path can round one RGBA8 step differently.
        // Split only its pair, reusing the two existing sparse descriptors.
        if (midpoint && (i == midpoint || rate - i == midpoint)) return !mirror;
        const bool other = (mask & (1u << (rate - i - 1))) != 0;
        return other == bool(mirror);
    }
};

struct Graph {
    U w, h, n;
    Format input, output;
    std::vector<Image> images;
    std::vector<Pass> passes;
    std::array<float, 121> weights{};
    bool model;
    U motion = 0; // final bidirectional field, shared with composition-only slots
    bool composeOnly;

    // Each realtime slot has its own upload buffer. Only patch the dense
    // fusion passes of an idle slot, never the original fixed settings.
    U phaseRate = 0, midpoint = 0; // one-based output, zero if absent
    const char *phaseSingle = nullptr, *phasePair = nullptr;
    void updatePhases(void *mapped, U rate, const float *times) {
        const U requested = times ? rate : 0;
        for (size_t i = 0; i < passes.size(); ++i) {
            const auto &p = passes[i];
            if (!p.rate || (p.rate != requested && p.rate != phaseRate)) continue;
            const U index = p.output - 2;
            // A split pair needs the correct time in its other single pass.
            // Restore all affected constants on the next fixed-rate call.
            Settings data = p.data;
            if (p.rate == requested)
                fxphase::set(data.weights, times, index, p.mirror ? p.mirror - 2 : index);
            std::memcpy(static_cast<uint8_t *>(mapped) + i * sizeof(Settings), &data, sizeof(data));
        }
        phaseRate = requested;
        midpoint = 0;
        for (U j = 1; j < requested; ++j)
            if (times[j - 1] == 0.5f) midpoint = j;
    }

    Graph(U width, U height, Format format, U multiplier, const float *params, Variants variants = {},
          bool composeOnly = false)
        : w(width), h(height), n(multiplier), input(format),
          output(outputFormat(format, variants.bgraOutput)),
          model(params != nullptr), composeOnly(composeOnly) {
        if (std::min(w, h) < 32 || std::max(w, h) > 16384 || n < 2 || n > FX_MAX_FLOW_MULTIPLIER || (model && n != 2))
            throw std::invalid_argument("Invalid size, multiplier or model");
        if (!variants.accepts(format) || (model && variants.color))
            throw std::invalid_argument("Mismatched HDR encoding, format or model");
        if (model) {
            for (size_t i = 0; i < weights.size(); ++i) {
                if (!std::isfinite(params[i])) throw std::invalid_argument("Non-finite model weight");
                weights[i] = params[i];
            }
        }
        images = {{w, h, input}, {w, h, input}};
        for (U i = 1; i < n; ++i)
            images.push_back({w, h, output});
        build(variants);
    }

    void build(Variants v) {
        std::vector<U> levels;
        const bool half = v.half && std::min(w, h) >= 40;
        // Also cover performance streams falling back to full flow at tiny sizes.
        const bool legacyFusion = v.performance && !half && !v.color && !model;
        if (v.color) {
            phaseSingle = half ? "phase_hdr_half_single" : "phase_hdr_single";
            phasePair = half ? "phase_hdr_half_pair" : "phase_hdr_paired";
        } else if (legacyFusion) {
            phaseSingle = "phase_legacy_single";
            phasePair = "phase_legacy_paired";
        } else {
            phaseSingle = half ? "phase_half_single" : "phase_single";
            phasePair = half ? "phase_half_pair" : "phase_paired";
        }
        U x = half ? (w + 1) / 2 : w, y = half ? (h + 1) / 2 : h;
        auto addLevel = [&](Format format) {
            U id = U(images.size());
            images.push_back({x, y, format});
            images.push_back({(x + 3) / 4, (y + 3) / 4, Half});
            return id;
        };
        U source = 0;
        if (v.compactLuma && std::min(x, y) >= 40) {
            const Settings shape{x, y, half ? w : 0, half ? h : 0};
            levels.push_back(addLevel(ByteLuma));
            x = (x + 1) / 2;
            y = (y + 1) / 2;
            levels.push_back(addLevel(ByteLuma));
            source = U(images.size());
            images.push_back({x, y, Luma});
            passes.push_back({half ? "compact_half_luma" : "balanced_luma", "luminance", shape,
                              (x + 7) / 8, (y + 7) / 8,
                              {0, 1, 0, 0}, 0, levels[0], 0, 0, levels[1], source});
        }
        while (levels.empty() || (levels.size() < (half ? 5 : 6) && std::min(x, y) >= 40)) {
            if (!levels.empty()) {
                x = (x + 1) / 2;
                y = (y + 1) / 2;
            }
            U id = addLevel(Luma);
            auto name = levels.empty() ? (half ? "half_luma" : "luma") : "shrink";
            passes.push_back({name,
                              levels.empty() ? "luminance" : "shrink",
                              {x, y, half && levels.empty() ? w : 0, half && levels.empty() ? h : 0},
                              (x + 7) / 8,
                              (y + 7) / 8,
                              {0, 1, source, 0},
                              0,
                              id});
            if (levels.empty() && v.color) {
                passes.back().name = half ? "hdr_half_luma" : "hdr_luma";
                passes.back().data.weights[123] = float(v.color);
            }
            levels.push_back(id);
            source = id;
        }
        // The flag is scratch owned by this slot. The search reads it via
        // the otherwise unused t0 without changing either root layout.
        U cut = U(images.size());
        images.push_back({1, 1, Luma});
        passes.push_back({"cut", "detectCut", {w, h, 0, 0}, 1, 1, {0, 1, source, 0}, 0, cut});
        if (v.color) {
            passes.back().name = "hdr_cut";
            passes.back().data.weights[123] = float(v.color);
        }
        U prior = 0;
        bool wide = v.wide;
#ifdef FX_AUTO_PAN
        wide |= !v.performance && !v.half && levels.size() == 6;
#endif
        for (auto it = levels.rbegin(); it != levels.rend(); ++it) {
            U id = *it;
            auto dim = images[id];
            bool large = std::max(dim.w, dim.h) > 400;
            bool paired = !prior && !model;
            U tile = paired ? 16 : 32;
            const char *name = paired ? (wide ? "wide" : "coarse") : "search";
            // Specialize only the known 25-tap region. Retain the generic
            // fallback for wide coarsest levels and the optional model path.
            if (!large && paired) name = wide ? "near_wide" : "near_coarse";
            if (!large && prior) name = "dense";
            if (prior && large) {
                name = "sparse";
                if (id == levels.front()) {
                    if (!half)
                        name = v.performance ? "fast_fine" : "fine";
                    else if (!v.performance)
                        name = "half_refine";
                }
            }
            passes.push_back({name,
                              "estimate",
                              {dim.w, dim.h, prior ? 0u : 1u, 0},
                              (dim.w + tile - 1) / tile,
                              (dim.h + tile - 1) / tile,
                              {cut, 1, id, prior},
                              1,
                              id + 1});
            prior = id + 1;
        }
#ifdef FX_VK_LINE_FLOW
        // Share the producer's corrected field with all composition-only slots.
        // Use t0 for the line fit so the existing descriptor layout stays valid.
        if (!model && !v.performance && !v.half && !v.color) {
            const U evidence = U(images.size()), matches = evidence+1, corrected = evidence+2;
            images.push_back({73, 96, Half});
            images.push_back({2, 9, Half});
            images.push_back({(w+3)/4, (h+3)/4, Half});
            const Settings shape{w, h, 0, 0};
            passes.push_back({"line_profiles", "lineProfiles", shape, 96, 1,
                              {0, 1, levels.front(), 0}, 0, evidence});
            passes.push_back({"line_consensus", "lineConsensus", shape, 2, 9,
                              {0, 1, 0, evidence}, 0, matches});
            passes.push_back({"line_correct", "correctLines", shape, (w+31)/32, (h+31)/32,
                              {matches, 1, levels.front(), prior}, 0, corrected});
            prior = corrected;
        }
#endif
        motion = prior;
        if (composeOnly) passes.clear();
        auto fusion = [&](U rate, U i, bool pair) {
            Settings settings{w, h, 0, model ? 0u : 1u};
            if (model) std::copy(weights.begin(), weights.end(), settings.weights);
            bool timed = 2 * i != rate;
            if (timed) {
                settings.weights[121] = float(i) / rate;
                settings.weights[122] = float(rate - i) / rate;
                settings.weights[0] = settings.weights[122];
                settings.weights[1] = settings.weights[121];
            }
            const char *name = model ? "model" : half ? "half_flow" : "flow";
            if (timed) name = pair ? (half ? "half_pair" : "paired") : (half ? "half_single" : "single");
            if (legacyFusion) name = !timed ? "legacy_flow" : pair ? "legacy_paired" : "legacy_single";
            if (v.color) {
                settings.weights[123] = float(v.color);
                if (!timed) name = half ? "hdr_half_flow" : "hdr_flow";
                else if (pair) name = half ? "hdr_half_pair" : "hdr_paired";
                else name = half ? "hdr_half_single" : "hdr_single";
            }
            passes.push_back({name,
                              timed ? "composeAt" : "compose",
                              settings,
                              pair ? (w + 15) / 16 : (w + 7) / 8,
                              pair ? (h + 3) / 4 : (h + 7) / 8,
                              {0, 1, 0, prior},
                              2,
                              i + 1,
                              pair ? rate - i + 1 : 0,
                              v.realtime ? rate : 0});
        };
        for (U rate = v.realtime ? 2 : n; rate <= n; ++rate) {
            for (U i = 1; 2 * i < rate; ++i) fusion(rate, i, true);
            for (U i = 1; i < rate; ++i)
                if (v.realtime || 2 * i == rate) fusion(rate, i, false);
        }
    }
};

// Custom kernels share descriptor layouts and group sizes with the fixed
// dispatches. Resolve only the needed pipelines, before recording commands.
template <class Pipeline> struct PhasePipelines {
    Pipeline single{}, pair{}, fixedMidpoint{};
    template <class Load> void prepare(const Graph &g, U count, Load load) {
        if (count > 1 && !pair) pair = load(Pass{g.phasePair, "composeAt"});
        if (!single) single = load(Pass{g.phaseSingle, "composeAt"});
    }
    Pipeline select(const Graph &g, const Pass &p, Pipeline original) const {
        if (!g.phaseRate || !p.rate) return original;
        if (p.output - 1 == g.midpoint) return fixedMidpoint;
        return p.mirror ? pair : single;
    }
};
} // namespace sdr
