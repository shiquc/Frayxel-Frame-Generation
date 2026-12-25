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
    bool additionalHud = false;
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
    bool selected(U multiplier, U mask) const {
        if (!rate) return true;
        if (rate != multiplier || !(mask & (1u << (output - 2)))) return false;
        // Images 0 and 1 are inputs. Phase i writes image i+1.
        const U i = output - 1;
        if (2 * i == rate) return true;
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
    bool additionalHud;

    // Each realtime slot has its own upload buffer. Only patch the dense
    // fusion passes of an idle slot, never the original fixed settings.
    U phaseRate = 0;
    const char *phaseSingle = nullptr, *phasePair = nullptr;
    void updatePhases(void *mapped, U rate, const float *times) {
        const U requested = times ? rate : 0;
        for (size_t i = 0; i < passes.size(); ++i) {
            const auto &p = passes[i];
            if (!p.rate || (p.rate != requested && p.rate != phaseRate)) continue;
            const U index = p.output - 2;
            if (!p.mirror && 2 * (index + 1) != p.rate) continue;
            Settings data = p.data;
            if (p.rate == requested)
                fxphase::set(data.weights, times, index, p.mirror ? p.mirror - 2 : index);
            std::memcpy(static_cast<uint8_t *>(mapped) + i * sizeof(Settings), &data, sizeof(data));
        }
        phaseRate = requested;
    }

    Graph(U width, U height, Format format, U multiplier, const float *params, Variants variants = {})
        : w(width), h(height), n(multiplier), input(format), output(outputFormat(format)),
          model(params != nullptr), additionalHud(variants.additionalHud) {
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

    // The stock kernels come from the verified, unmodified upstream source.
    // Opt into the enhanced baked-HUD graph without changing phase contracts.
    const char *hudKernel(const char *name) const {
#ifdef FX_PAIR_HUD
        if (additionalHud) {
            if (!std::strcmp(name, "cut")) return "enhanced_cut";
            if (!std::strcmp(name, "hdr_cut")) return "enhanced_hdr_cut";
            if (!std::strcmp(name, "flow")) return "enhanced_flow";
            if (!std::strcmp(name, "paired")) return "enhanced_paired";
            if (!std::strcmp(name, "single")) return "enhanced_single";
            if (!std::strcmp(name, "half_flow")) return "enhanced_half_flow";
            if (!std::strcmp(name, "half_pair")) return "enhanced_half_pair";
            if (!std::strcmp(name, "half_single")) return "enhanced_half_single";
            if (!std::strcmp(name, "hdr_flow")) return "enhanced_hdr_flow";
            if (!std::strcmp(name, "hdr_paired")) return "enhanced_hdr_paired";
            if (!std::strcmp(name, "hdr_single")) return "enhanced_hdr_single";
            if (!std::strcmp(name, "hdr_half_flow")) return "enhanced_hdr_half_flow";
            if (!std::strcmp(name, "hdr_half_pair")) return "enhanced_hdr_half_pair";
            if (!std::strcmp(name, "hdr_half_single")) return "enhanced_hdr_half_single";
            if (!std::strcmp(name, "phase_single")) return "enhanced_phase_single";
            if (!std::strcmp(name, "phase_paired")) return "enhanced_phase_paired";
            if (!std::strcmp(name, "phase_half_single")) return "enhanced_phase_half_single";
            if (!std::strcmp(name, "phase_half_pair")) return "enhanced_phase_half_pair";
            if (!std::strcmp(name, "phase_hdr_single")) return "enhanced_phase_hdr_single";
            if (!std::strcmp(name, "phase_hdr_paired")) return "enhanced_phase_hdr_paired";
            if (!std::strcmp(name, "phase_hdr_half_single")) return "enhanced_phase_hdr_half_single";
            if (!std::strcmp(name, "phase_hdr_half_pair")) return "enhanced_phase_hdr_half_pair";
        }
#endif
        return name;
    }

    void build(Variants v) {
        std::vector<U> levels;
        const bool half = v.half && std::min(w, h) >= 40;
        if (v.color) {
            phaseSingle = half ? "phase_hdr_half_single" : "phase_hdr_single";
            phasePair = half ? "phase_hdr_half_pair" : "phase_hdr_paired";
        } else {
            phaseSingle = half ? "phase_half_single" : "phase_single";
            phasePair = half ? "phase_half_pair" : "phase_paired";
        }
        phaseSingle = hudKernel(phaseSingle);
        phasePair = hudKernel(phasePair);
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
        passes.back().name = hudKernel(passes.back().name);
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
        U hud = 0;
#ifdef FX_PAIR_HUD
        if (additionalHud) {
            constexpr U stateTile = 64;
            const U stateW = (w + stateTile - 1) / stateTile, stateH = (h + stateTile - 1) / stateTile;
            U stateEvidence = U(images.size());
            images.push_back({2 * stateW, stateH, Half});
            Settings stateSettings{w, h, 0, 0};
            stateSettings.weights[123] = float(v.color);
            passes.push_back({v.color ? "hud_state_hdr" : "hud_state",
                              "hudStateTiles",
                              stateSettings,
                              stateW,
                              stateH,
                              {0, 1, cut, 0},
                              1,
                              stateEvidence});
            U stateRegion = U(images.size());
            images.push_back({1, 1, Half});
            passes.push_back({"hud_state_reduce",
                              "hudStateRegion",
                              stateSettings,
                              1,
                              1,
                              {0, 1, cut, stateEvidence},
                              1,
                              stateRegion});
            hud = U(images.size());
            constexpr U hudTile = 12;
            const U hudW = 2 * ((w + hudTile - 1) / hudTile), hudH = (h + hudTile - 1) / hudTile;
            images.push_back({hudW, hudH, Half});
            Settings hs{w, h, 0, 0};
            hs.weights[123] = float(v.color);
            const char *hudName = v.color ? (half ? "hud_hdr_half" : "hud_hdr") : (half ? "hud_half" : "hud");
            passes.push_back(
                {hudName, "hudMotionTiles", hs, (hudW + 7) / 8, (hudH + 7) / 8, {0, 1, 0, prior}, 1, hud});
            constexpr U componentTile = 80;
            const U componentW = (w + componentTile - 1) / componentTile,
                    componentH = (h + componentTile - 1) / componentTile;
            U components = U(images.size());
            images.push_back({2 * componentW, componentH, Half});
            passes.push_back({v.color ? "hud_components_hdr" : "hud_components",
                              "hudComponents",
                              hs,
                              componentW,
                              componentH,
                              {0, 1, 0, 0},
                              1,
                              components});
            U spread = U(images.size());
            images.push_back({hudW, hudH, Half});
            passes.push_back({"hud_spread",
                              "hudSpread",
                              hs,
                              (hudW + 7) / 8,
                              (hudH + 7) / 8,
                              {stateRegion, 1, components, hud},
                              1,
                              spread});
            U support = U(images.size());
            images.push_back({std::max(hudW, 2 * ((w + 7) / 8)), hudH + (h + 7) / 8, Half});
            passes.push_back({v.color ? "hud_edge_map_hdr" : "hud_edge_map",
                              "hudEdgeMap",
                              hs,
                              (w + 7) / 8,
                              (h + 7) / 8,
                              {0, 1, 0, spread},
                              1,
                              support});
            hud = support;
        }
#endif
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
            if (v.color) {
                settings.weights[123] = float(v.color);
                if (!timed) name = half ? "hdr_half_flow" : "hdr_flow";
                else if (pair) name = half ? "hdr_half_pair" : "hdr_paired";
                else name = half ? "hdr_half_single" : "hdr_single";
            }
            passes.push_back({hudKernel(name),
                              timed ? "composeAt" : "compose",
                              settings,
                              pair ? (w + 15) / 16 : (w + 7) / 8,
                              pair ? (h + 3) / 4 : (h + 7) / 8,
                              {0, 1, hud, prior},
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
    Pipeline single{}, pair{};
    template <class Load> void prepare(const Graph &g, U count, Load load) {
        if (count > 1 && !pair) pair = load(Pass{g.phasePair, "composeAt"});
        if ((count & 1) && !single) single = load(Pass{g.phaseSingle, "composeAt"});
    }
    Pipeline select(const Graph &g, const Pass &p, Pipeline original) const {
        if (!g.phaseRate || !p.rate) return original;
        return p.mirror ? pair : single;
    }
};
} // namespace sdr
