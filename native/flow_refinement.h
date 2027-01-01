#pragma once

// Included after the graph's Image, Settings and Pass definitions. Both
// desktop and portable graphs use t0 for the optional third input, t2/t3
// for the primary pair and u0 for a fresh, independently tracked grid.
namespace sdr {
#ifdef FX_RANKED_FLOW
inline U refineLevel(std::vector<Image> &images, std::vector<Pass> &passes,
                     const std::vector<U> &levels, U index, U flow, bool half) {
    const Image grid = images[flow];
    const Settings shape{grid.w, grid.h, 0, 0};
    const U x = (grid.w + 7) / 8, y = (grid.h + 7) / 8;
    const U next = U(images.size());
    // A half-resolution pyramid starts at logical level one.
    if (index == (half ? 0u : 1u)) {
        images.push_back(grid);
        passes.push_back({"ranked_smooth", "main", shape, x, y,
                          {0, 1, flow, levels[index]}, 0, next});
        return next;
    }
    if (!half && index == 2 && levels.size() >= 4) {
        const U parent = levels[3];
        const Image coarse = images[parent + 1];
        images.push_back(coarse);
        images.push_back(grid);
        images.push_back(grid);
        passes.push_back({"ranked_search", "main", {coarse.w, coarse.h, 0, 0}, coarse.w, coarse.h,
                          {0, 1, parent, parent + 1}, 0, next});
        passes.push_back({"ranked_rank", "main", shape, x, y,
                          {next, 1, flow, levels[index]}, 0, next + 1});
        passes.push_back({"ranked_confidence", "main", shape, x, y,
                          {next + 1, 1, flow, levels[index]}, 0, next + 2});
        return next + 2;
    }
    return flow;
}
#endif

#ifdef FX_LINE_FLOW
inline U correctRails(std::vector<Image> &images, std::vector<Pass> &passes,
                      U w, U h, U luma, U flow) {
    const U evidence = U(images.size()), matches = evidence + 1, corrected = evidence + 2;
    images.push_back({73, 96, Half});
    images.push_back({2, 9, Half});
    images.push_back({(w+3)/4, (h+3)/4, Half});
    const Settings shape{w, h, 0, 0};
    passes.push_back({"line_profiles", "lineProfiles", shape, 96, 1,
                      {0, 1, luma, 0}, 0, evidence});
    passes.push_back({"line_consensus", "lineConsensus", shape, 2, 9,
                      {0, 1, 0, evidence}, 0, matches});
    passes.push_back({"line_correct", "correctLines", shape, (w+31)/32, (h+31)/32,
                      {matches, 1, luma, flow}, 0, corrected});
    return corrected;
}
#endif

// Standalone half flow and full-resolution Performance must keep their
// original composition kernels, including when a tiny image falls back.
struct FusionKernels {
    const char *midpoint, *single, *pair, *phaseSingle, *phasePair;
    const char *select(bool timed, bool paired) const {
        return !timed ? midpoint : paired ? pair : single;
    }
};
inline const FusionKernels &fusionKernels(bool hdr, bool performance, bool half) {
    static constexpr FusionKernels standard{"flow", "single", "paired", "phase_single", "phase_paired"};
    static constexpr FusionKernels hdrStandard{"hdr_flow", "hdr_single", "hdr_paired",
                                             "phase_hdr_single", "phase_hdr_paired"};
    static constexpr FusionKernels halfFlow{"half_flow", "half_single", "half_pair",
                                          "phase_half_single", "phase_half_pair"};
    static constexpr FusionKernels hdrHalf{"hdr_half_flow", "hdr_half_single", "hdr_half_pair",
                                         "phase_hdr_half_single", "phase_hdr_half_pair"};
    static constexpr FusionKernels legacy{"legacy_flow", "legacy_single", "legacy_paired",
                                        "phase_legacy_single", "phase_legacy_paired"};
#ifdef FX_RANKED_FLOW
    if (performance && half) {
        static constexpr FusionKernels fast{"fast_flow", "fast_single", "fast_paired",
                                           "phase_fast_single", "phase_fast_paired"};
        static constexpr FusionKernels hdrFast{"hdr_fast_flow", "hdr_fast_single", "hdr_fast_paired",
                                              "phase_hdr_fast_single", "phase_hdr_fast_paired"};
        return hdr ? hdrFast : fast;
    }
#endif
#if defined(FX_RANKED_FLOW) || defined(FX_HDR_EDGES)
    if (hdr && performance && !half) {
        static constexpr FusionKernels hdrLegacy{"hdr_legacy_flow", "hdr_legacy_single", "hdr_legacy_paired",
                                                "phase_hdr_legacy_single", "phase_hdr_legacy_paired"};
        return hdrLegacy;
    }
#endif
    if (half) return hdr ? hdrHalf : halfFlow;
    return hdr ? hdrStandard : performance ? legacy : standard;
}
} // namespace sdr
