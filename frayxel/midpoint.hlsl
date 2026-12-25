// All coordinates are pixel-centered (top left = 0,0). RG = A->B, BA = B->A.
cbuffer Settings : register(b0) {
    uint2 size;
    uint coarsest;
    uint passValue; // compose: 1 for flow-only, gather: number of samples
    float4 weights[31];  // 8 x 12, 12 hidden biases, 12 output weights, scalar bias
};
#ifdef FX_FLOW_COARSE
// This variant is dispatched only for the first grid. Let the compiler
// remove the intermediate searches and all reads of the previous grid.
#define coarsest 1
#elif defined(FX_SPARSE_GRID)
// Only non-final pyramid levels with a prior and long edge > 400.
#define coarsest 0
#endif
Texture2D<float4> imageA : register(t0);
Texture2D<float4> imageB : register(t1);
Texture2D<float2> luma : register(t2);
Texture2D<float4> vectors : register(t3);
#ifdef FX_PAIR_HUD
Texture2D<float4> hudMotion : register(t2);
#endif
StructuredBuffer<uint> indices : register(t4);
SamplerState linearClamp : register(s0);
#ifdef __spirv__
// The native Vulkan experiment binds several storage formats to these
// write-only images. The host enables shaderStorageImageWriteWithoutFormat.
#define FX_STORE [[vk::image_format("unknown")]]
#else
#define FX_STORE
#endif
FX_STORE RWTexture2D<float2> nextLuma : register(u0);
FX_STORE RWTexture2D<float4> nextVectors : register(u1);
FX_STORE RWTexture2D<float4> outputImage : register(u2);

#ifdef FX_HDR
// HDR kernels are separate from SDR. The last padding float is 1 for
// linear scRGB and 2 for full-range PQ/BT.2020. Light unit = 80 cd/m^2.
bool isPQ() { return weights[30].w == 2.0; }

float3 linearLight(float3 code) {
    [branch] if (!isPQ()) return code;
    float3 p = pow(saturate(code), 32.0 / 2523.0);
    return 125.0 * pow(max(p - 3424.0/4096.0, 0) /
                       (2413.0/128.0 - (2392.0/128.0)*p), 16384.0/2610.0);
}

float3 outputCode(float3 light) {
    [branch] if (!isPQ()) return light;
    float3 p = pow(saturate(light / 125.0), 2610.0/16384.0);
    return pow((3424.0/4096.0 + (2413.0/128.0)*p) /
               (1.0 + (2392.0/128.0)*p), 2523.0/32.0);
}

// Only motion, cut and confidence metrics use bounded contrast. Signed
// wide-gamut components and highlights stay linear through all RGB blends.
float3 contrast(float3 light) {
    return light / (0.75 + abs(light));
}
float hdrLuma(float3 code) {
    if (isPQ()) return dot(code, float3(0.2627, 0.6780, 0.0593));
    float y = max(0, dot(code, float3(0.2126, 0.7152, 0.0722)));
    return sqrt(y / (1.0 + y));
}
#endif

[numthreads(8,8,1)]
void luminance(uint2 p : SV_DispatchThreadID) {
    if (any(p >= size)) return;
#ifdef FX_HDR
#ifdef FX_HALF_FLOW
    float2 uv = (2.0 * p + 1) / float2(coarsest, passValue);
    nextLuma[p] = float2(hdrLuma(imageA.SampleLevel(linearClamp, uv, 0).rgb),
                         hdrLuma(imageB.SampleLevel(linearClamp, uv, 0).rgb));
#else
    nextLuma[p] = float2(hdrLuma(imageA[p].rgb), hdrLuma(imageB[p].rgb));
#endif
#else
    const float3 coeff = float3(0.299, 0.587, 0.114);
#ifdef FX_HALF_FLOW
    // The first level is already half-size. Use the original dimensions
    // (including odd edges) and sample the centre of each 2x2 source block.
    float2 uv = (2.0 * p + 1) / float2(coarsest, passValue);
    nextLuma[p] = float2(dot(imageA.SampleLevel(linearClamp, uv, 0).rgb, coeff),
                         dot(imageB.SampleLevel(linearClamp, uv, 0).rgb, coeff));
#else
    nextLuma[p] = float2(dot(imageA[p].rgb, coeff), dot(imageB[p].rgb, coeff));
#endif
#endif
}

[numthreads(8,8,1)]
void shrink(uint2 p : SV_DispatchThreadID) {
    if (any(p >= size)) return;
    uint w, h;
    luma.GetDimensions(w, h);
    nextLuma[p] = luma.SampleLevel(linearClamp, (2.0 * p + 1) / float2(w,h), 0);
}

#ifdef FX_AUTO_CUT
// Outside the reachable displacement of a six-level search (and exactly
// representable in FP16). All grid cells carry the same marker on a cut.
static const float CUT_MOTION = 16384.0;
// One group per pair. Compare spatial change with distribution change: a
// fast pan can move every pixel while retaining the same luminance histogram.
groupshared int cutBins[16];
groupshared float4 cutStats[256];
groupshared uint cutCount[256];
[numthreads(16,16,1)]
void detectCut(uint2 p : SV_GroupThreadID, uint lane : SV_GroupIndex) {
    if (passValue) {
        if (!lane) nextLuma[uint2(0, 0)] = 0;
        return;
    }
    if (lane < 16) cutBins[lane] = 0;
    float2 uv = (p + 0.5) / 16.0;
    float2 light = saturate(luma.SampleLevel(linearClamp, uv, 0));
    float3 a = imageA.SampleLevel(linearClamp, uv, 0).rgb;
    float3 b = imageB.SampleLevel(linearClamp, uv, 0).rgb;
#ifdef FX_HDR
    if (!isPQ()) {
        a = contrast(a);
        b = contrast(b);
    }
#endif
    float delta = abs(light.x - light.y);
    cutStats[lane] = float4(a - b, delta);
    cutCount[lane] = delta > 0.08 ? 1 : 0;
    GroupMemoryBarrierWithGroupSync();
    uint2 bins = min(uint2(light * 16), 15);
    InterlockedAdd(cutBins[bins.x], 1);
    InterlockedAdd(cutBins[bins.y], -1);
    [unroll] for (uint stride = 128; stride > 0; stride >>= 1) {
        if (lane < stride) {
            cutStats[lane] += cutStats[lane + stride];
            cutCount[lane] += cutCount[lane + stride];
        }
        GroupMemoryBarrierWithGroupSync();
    }
    if (!lane) {
        int distance = 0;
        [unroll] for (uint j = 0; j < 16; ++j) distance += abs(cutBins[j]);
        float4 avg = cutStats[0] / 256;
        // A strong hue change can leave luminance almost unchanged.
        float tint = max(avg.r, max(avg.g, avg.b)) - min(avg.r, min(avg.g, avg.b));
        bool cut = (avg.w > 0.115 && cutCount[0] >= 140 && distance >= 108) || tint > 0.32;
#ifdef FX_PAIR_HUD
        // A coarse inexpensive gate: only nearly static pairs merit the
        // detailed localized selection-state analysis. The detailed pass
        // checks stationary structure; this flag alone changes no output.
        bool uiCandidate = !cut && avg.w > 0.00005 && avg.w < 0.035 && cutCount[0] < 30;
        nextLuma[uint2(0, 0)] = float2(cut ? 1 : 0, uiCandidate ? 1 : 0);
#else
        nextLuma[uint2(0, 0)] = float2(cut ? 1 : 0, 0);
#endif
    }
}
#endif

// A compact vector grid with one vector pair per 4x4 block. Grid spacing stays
// exactly four pixels even when the image has a partial block at the edge.
float4 atGrid(float2 p) {
    uint w, h;
    vectors.GetDimensions(w, h);
    return vectors.SampleLevel(linearClamp, (p + 0.5) / (4 * float2(w,h)), 0);
}

// Limit outliers to the middle two neighbours, i.e. a component-wise
// five-point median. Ease off near stationary regions and motion boundaries.
float4 consistentPrior(float2 p) {
    float4 v = atGrid(p);
    float4 a = atGrid(p - float2(4, 0)), b = atGrid(p + float2(4, 0));
    float4 c = atGrid(p - float2(0, 4)), d = atGrid(p + float2(0, 4));
    float4 lo = max(min(a,b), min(c,d)), hi = min(max(a,b), max(c,d));
    float4 median = clamp(v, min(lo,hi), max(lo,hi));
    float4 support = min(abs(a) + abs(b), abs(c) + abs(d));
    return lerp(v, median, saturate(min(support, abs(v))));
}

float2 patchCosts(float2 center, float2 delta, float spacing) {
#ifdef FX_FINE_GRID
    // Use the same nine taps for local and coarse motion candidates.
    const int extent = 1;
#else
    const int extent = 2;
#ifdef FX_SPARSE_GRID
    const bool sparse = true;
#else
    bool sparse = max(size.x, size.y) > 400;
#endif
#endif
    float2 cost = 0;
    [unroll] for (int y = -extent; y <= extent; y++) {
        [unroll] for (int x = -extent; x <= extent; x++) {
#ifndef FX_FINE_GRID
            if (sparse && ((x + y) & 1)) continue;
#endif
            float stepSize = spacing;
#ifdef FX_FINE_GRID
            // Reach across a fast silhouette on the axes, but keep the
            // diagonal samples closer to avoid picking up another layer.
            if (x * y == 0 && spacing > 3) stepSize = 12;
#endif
            float2 p = center + float2(x,y) * stepSize + 0.5;
            float2 a = luma.SampleLevel(linearClamp, p / size, 0);
            float2 b = luma.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost += abs(a - b.yx);
        }
    }
#ifndef FX_FINE_GRID
    // Keep the penalty relative to a 25-tap cost on intermediate levels.
    // Preserve the generic shader's conditional scaling even when tap
    // selection is specialized. Folding it into the penalty changes ties.
    if (max(size.x, size.y) > 400) cost *= 25.0 / 13.0;
#endif
    return cost;
}

// A single-direction search needs only one component. The direction is a
// compile-time constant, so the unused component drops out of the shader.
float patchCost(float2 center, float2 delta, bool reverse, float spacing) {
    float2 cost = patchCosts(center, delta, spacing);
    return reverse ? cost.y : cost.x;
}

// Keep the anchor fixed so the neighbourhood does not depend on loop order.
void refineHalf(float2 p, bool reverse, float spacing, float strength,
                inout float2 best, inout float cost) {
    float2 anchor = best;
    [loop] for (int x = -1; x <= 1; ++x) {
        [loop] for (int y = -1; y <= 1; ++y) {
            if (x == 0 && y == 0) continue;
            float2 d = anchor + 0.5 * float2(x, y);
            float trial = patchCost(p, d, reverse, spacing) + strength * length(d);
            if (trial < cost) {
                cost = trial;
                best = d;
            }
        }
    }
}

#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)
void refineCoarse(float2 p, bool reverse, float spacing, float strength,
                  float2 inner, float innerCost, float staticCost,
                  inout float2 best, inout float cost) {
    // Recheck moving alternatives at least one grid cell away. Only
    // favour shorter motion if the refined patch also matches closely.
    // Small raw changes (especially in shadows) do not support a switch.
    if (staticCost >= 1 && any(inner != 0) && length(best - inner) >= 4) {
        refineHalf(p, reverse, spacing, strength, inner, innerCost);
        if (innerCost < 0.5 && innerCost < cost + 0.08 * (length(best) - length(inner))) {
            best = inner;
            cost = innerCost;
        }
    }
    // Refine a poor integer match before the next level doubles its error.
    if (cost > 1) refineHalf(p, reverse, spacing, strength, best, cost);
}
#endif

#ifdef FX_PAIRED_COARSE
#if defined(FX_WIDE_MOTION) && defined(FX_PAN_SUPPORT) && defined(FX_AUTO_CUT)
#define FX_GUARDED_PAN 1
#endif
// Both directions start at zero and visit the same 9x9 offsets in the same
// order. Read each pair of patches once, but keep independent winners and
// half-pixel refinements. Strict comparisons preserve ties, including zero.
float4 pairedCoarse(float2 p, out float4 local) {
    local = 0;
    float spacing = max(size.x, size.y) > 100 ? 1.85 : 1.5;
    const float strength = 0.003;
    float2 staticCost = patchCosts(p, 0, spacing);
    [branch] if (staticCost.x == 0) return 0;
    float2 cost = staticCost, innerCost = staticCost;
    float4 best = 0, inner = 0;
    [loop] for (int y = -4; y <= 4; ++y) {
        [loop] for (int x = -4; x <= 4; ++x) {
            float2 d = float2(x, y);
            float2 trial = patchCosts(p, d, spacing) + strength * length(d);
            if (max(abs(x), abs(y)) <= 2) {
                if (trial.x < innerCost.x) inner.xy = d;
                if (trial.y < innerCost.y) inner.zw = d;
                innerCost = min(innerCost, trial);
            }
            if (trial.x < cost.x) best.xy = d;
            if (trial.y < cost.y) best.zw = d;
            cost = min(cost, trial);
        }
    }
    refineCoarse(p, false, spacing, strength, inner.xy, innerCost.x, staticCost.x, best.xy, cost.x);
    refineCoarse(p, true, spacing, strength, inner.zw, innerCost.y, staticCost.y, best.zw, cost.y);
#ifdef FX_WIDE_MOTION
    // Rapid horizontal pans can exceed the +/-4 coarse search radius.
    // Keep each direction's refined local answer unless a distant match
    // beats it by at least 20% after paying a separate long-range penalty.
    local = best;
#ifdef FX_GUARDED_PAN
    const float trigger = 0.35, penalty = 0.05;
#else
    const float trigger = 1.0, penalty = 0.12;
#endif
    [branch] if (any(cost > trigger)) {
        float2 limit = cost * 0.8;
        float2 wideCost = limit;
        [loop] for (int row = -1; row <= 1; ++row) {
            [loop] for (int step = 5; step <= 10; ++step) {
                [loop] for (int side = -1; side <= 1; side += 2) {
                    float2 d = float2(step * side, row);
                    float2 trial = patchCosts(p, d, spacing) + strength * length(d) + penalty;
                    if (cost.x > trigger && trial.x < wideCost.x) best.xy = d;
                    if (cost.y > trigger && trial.y < wideCost.y) best.zw = d;
                    wideCost = min(wideCost, trial);
                }
            }
        }
    }
#endif
    return best;
}
#endif

#ifdef FX_PROBE_REUSE
// Keep one distinct alternative while visiting the existing search trials.
// If a new winner absorbs the runner, older discarded trials stay discarded.
void trackRunner(float2 d, float trial, float2 best, float cost,
                 inout float2 runner, inout float runnerCost) {
    bool distinct = dot(d - best, d - best) >= 9;
    if (trial < cost) {
        if (distinct) {
            runner = best;
            runnerCost = cost;
        } else if (dot(d - runner, d - runner) < 9) {
            runnerCost = 1e6;
        }
    } else if (distinct && trial < runnerCost) {
        runner = d;
        runnerCost = trial;
    }
}
#define TRACK_RUNNER trackRunner(d, trial, best, cost, runner, runnerCost)
float2 search(float2 p, float2 prior, bool reverse, out float2 runner, out float finalCost) {
    runner = 0;
    finalCost = -1; // Static early exit. A moving match can also cost exactly zero.
    float runnerCost = 1e6;
#else
#define TRACK_RUNNER
float2 search(float2 p, float2 prior, bool reverse) {
#endif
    // Use a single footprint for the entire search, including zero motion.
    // Fast motion uses diagonal offsets of (+/-7, +/-7) and axial offsets of 12.
    // Keep the 7x7 footprint for slow motion and thin stationary details.
#ifdef FX_FINE_GRID
    float spacing = dot(prior, prior) > 24.0 * 24.0 ? 7.0 : 3.0;
#else
    float spacing = max(size.x, size.y) > 100 ? 1.85 : 1.5;
#endif
    float2 best = 0;
    float strength = lerp(0.003, 0.12, saturate(length(prior)));
    float cost = patchCost(p, best, reverse, spacing);
#if defined(FX_FINE_GRID) && defined(FX_PROBE_TRIALS)
    // Offline only. A sentinel distinguishes early exits from a zero prediction.
    return cost == 0 ? float2(30000, 30000) : round(prior);
#endif
    // The static penalty also vanishes here. All trials are nonnegative
    // and ties keep the current winner, so no search can beat this match.
    [branch] if (cost == 0) return best;
    // Penalize false stops on a moving surface, but keep exact static matches.
    cost += strength * min(length(prior), 4) * saturate(cost * 8);
    float2 base = round(prior);
#ifdef FX_FINE_GRID
#ifdef FX_PERFORMANCE
    // Keep subpixel motion from the pyramid. Along with zero and the two
    // coarse cells below this gives four trials without an axial search.
    float interpolated = patchCost(p, prior, reverse, spacing);
    if (interpolated < cost) {
        cost = interpolated;
        best = prior;
    }
#else
    // Spend five trials on local refinement and two on distinct motion
    // layers. A smoothed prior can land between foreground and background.
    [loop] for (int i = 0; i < 5; ++i) {
        float2 offset = i == 0 ? float2(0, 0) :
                        i == 1 ? float2(1, 0) : i == 2 ? float2(-1, 0) :
                        i == 3 ? float2(0, 1) : float2(0, -1);
        float2 d = base + offset;
        float trial = patchCost(p, d, reverse, spacing) + strength * length(d - prior);
        if (trial < cost) {
            cost = trial;
            best = d;
        }
    }
#endif
    // Take the nearest coarse vector and the one diagonally across
    // the interpolation cell, without averaging the two velocities.
    float2 grid = (p + 0.5) / 8;
    [loop] for (int j = 0; j < 2; ++j) {
        float2 cell = floor(grid);
        if (j == 1) cell += sign(frac(grid) - 0.5);
        float4 v = atGrid(4 * (cell + 0.5) - 0.5);
        float2 d = 2 * (reverse ? v.zw : v.xy);
        float trial = patchCost(p, d, reverse, spacing) + 0.01 * min(length(d - prior), 4);
        if (trial < cost) {
            cost = trial;
            best = d;
        }
    }
#else
#ifdef FX_SPARSE_GRID
    const int radius = 1;
#else
    int radius = coarsest ? 4 : (max(size.x, size.y) > 400 ? 1 : 2);
#endif
#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)
    // The central 5x5 is already part of the 9x9 search. Keep its winner
    // in case a distant repeat looks better at integer coordinates.
    float2 inner = 0;
    float innerCost = cost;
    float staticCost = cost;
#endif
    [loop] for (int y = -radius; y <= radius; ++y) {
        [loop] for (int x = -radius; x <= radius; ++x) {
            float2 d = base + float2(x,y);
            float trial = patchCost(p, d, reverse, spacing) + strength * length(d - prior);
#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)
            if (max(abs(x), abs(y)) <= 2 && trial < innerCost) {
                inner = d;
                innerCost = trial;
            }
#endif
            TRACK_RUNNER;
            if (trial < cost) {
                cost = trial;
                best = d;
            }
        }
    }
#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)
    if (coarsest) {
        refineCoarse(p, reverse, spacing, strength, inner, innerCost, staticCost, best, cost);
    }
#else
    if (coarsest && cost > 1) refineHalf(p, reverse, spacing, strength, best, cost);
#endif

#ifndef FX_SPARSE_GRID
    // A slow prior can belong to the background. On one coarse level,
    // try 16 distant offsets around zero if local matching still fails.
    uint longEdge = max(size.x, size.y);
    if (!coarsest && longEdge > 100 && longEdge <= 200 && cost > 2 && dot(prior, prior) < 9) {
        [loop] for (int side = 0; side < 4; ++side) {
            [loop] for (int i = -2; i < 2; ++i) {
                float2 d = side < 2 ? float2(8, 4*i) : float2(-4*i, 8);
                if (side & 1) d = -d;
                // Every offset is at least five pixels from this prior:
                // the usual 0.08 * min(distance, 4) penalty is saturated.
                float trial = patchCost(p, d, reverse, spacing) + 0.32;
                TRACK_RUNNER;
                if (trial < cost) {
                    cost = trial;
                    best = d;
                }
            }
        }
    }

    // A thin moving surface can miss all four diagonal neighbours.
    // On one intermediate level, also sample one coarse grid step along
    // each axis. Only let faster motion challenge an uncertain local fit.
    if (!coarsest && longEdge > 200 && longEdge <= 400 && cost > 1) {
        float2 center = (p + 0.5) * 0.5 - 0.5;
        [loop] for (int k = 0; k < 4; ++k) {
            float2 direction = k < 2 ? float2(1, 0) : float2(0, 1);
            float4 v = atGrid(center + direction * ((k & 1) ? -4 : 4));
            float2 d = 2 * (reverse ? v.zw : v.xy);
            // Reserve axial propagation for motion beyond one grid cell.
            // Slow neighbours can follow a different part of a repeating surface.
            if (length(d) > max(length(prior) + 2, 4)) {
                float trial = patchCost(p, d, reverse, spacing) + 0.08 * min(length(d - prior), 4);
                TRACK_RUNNER;
                if (trial < cost) {
                    cost = trial;
                    best = d;
                }
            }
        }
    }
#endif

    // At a silhouette the interpolated prior can lie between two objects'
    // velocities. Try motion from four surrounding regions independently.
    if (!coarsest) {
        // Freeze the local cost before testing any neighbours. If the
        // 13-tap fit is poor, reach farther across a possible occlusion.
        // Use the tighter stencil at small scales to limit aliasing.
        float span = max(size.x, size.y) > 400 && cost > 1.0 ? 4.0 : 3.0;
        float2 cell = floor((p + 0.5) / 8 - 0.5);
        [loop] for (int i = 0; i < 4; ++i) {
            float2 corner = float2(i & 1, i >> 1);
            float2 neighbor = cell + 0.5 + (corner - 0.5) * span;
            float4 v = atGrid(4 * neighbor - 0.5);
            float2 d = 2 * (reverse ? v.zw : v.xy);
            // Keep the stronger penalty at small scales where repeated patterns alias.
            float penalty = max(size.x, size.y) > 400 && length(d) > length(prior) + 1 ? 0.02 : 0.08;
            float trial = patchCost(p, d, reverse, spacing) + penalty * min(length(d - prior), 4);
            TRACK_RUNNER;
            if (trial < cost) {
                cost = trial;
                best = d;
            }
        }
    }
#endif
#ifdef FX_PROBE_REUSE
    if (runnerCost == 1e6) runner = best;
    finalCost = cost;
#endif
#ifdef FX_HALF_REFINE
    // At half resolution a one-pixel change moves the full image by two.
    // Recheck the local match on each axis without the coarse prior penalty.
    float2 anchor = best;
    float score = patchCost(p, anchor, reverse, spacing);
    [loop] for (int j = 0; j < 4; ++j) {
        float2 axis = j < 2 ? float2(0.5, 0) : float2(0, 0.5);
        float2 d = anchor + ((j & 1) ? axis : -axis);
        float trial = patchCost(p, d, reverse, spacing);
        if (trial < score) {
            score = trial;
            best = d;
        }
    }
#endif
    return best;
}
#undef TRACK_RUNNER

#ifdef FX_PROBE_DUAL
// Offline only: use BA for an independent A->B hypothesis. Swap the input
// images to measure B->A without adding a texture to the runtime.
float2 alternateMotion(uint2 id, float2 p, float2 prior, float2 best) {
    uint edge = max(size.x, size.y);
    if (coarsest || edge <= 100) return best;
#ifdef FX_FINE_GRID
    float spacing = dot(prior, prior) > 24.0 * 24.0 ? 7.0 : 3.0;
#else
    float spacing = 1.85;
#endif
    if (patchCost(p, 0, false, spacing) == 0) return 0;
    float2 anchor = 2 * vectors[id / 2].zw;
    if (edge > 800) return anchor;
    bool seed = edge <= 200;
    if (!seed && length(anchor - best) < 3) return best;
    int radius = seed ? 4 : 1;
    float2 winner = best;
    float minimum = 1e6;
    [loop] for (int y = -radius; y <= radius; ++y) {
        [loop] for (int x = -radius; x <= radius; ++x) {
            float2 offset = float2(x, y);
            float2 motion = seed ? 2 * offset : anchor + offset;
            if (seed && length(motion - best) < 3) continue;
            float error = patchCost(p, motion, false, spacing);
            if (error < minimum) {
                minimum = error;
                winner = motion;
            }
        }
    }
    return winner;
}
#endif

#ifdef FX_PROBE_GATES
Texture2D<float4> alternatives : register(t5);
RWTexture2D<float4> nextAlternatives : register(u4);
void gateEstimate(uint2 id, float2 p, float4 prior);
#endif

#ifdef FX_GUARDED_PAN
// At most 32 votes in a 4x4 group. Pack the two directions in separate
// bytes and count reverse matches in the forward convention.
groupshared uint directionVotes;
uint panVote(float x) {
    return x >= 5 ? 1u : (x <= -5 ? 256u : 0u);
}

[numthreads(4,4,1)]
void estimate(uint2 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    if (lane == 0) directionVotes = 0;
    GroupMemoryBarrierWithGroupSync();
    bool valid = all(id < (size + 3) / 4);
    bool cut = imageA[uint2(0, 0)].x != 0;
    float4 local = 0, trial = 0;
    uint a = 0, b = 0;
    if (valid && !cut) {
        float2 p = min(id * 4.0 + 1.5, float2(size) - 1);
        trial = pairedCoarse(p, local);
        a = panVote(trial.x);
        b = panVote(-trial.z);
        if (a + b != 0) InterlockedAdd(directionVotes, a + b);
    }
    // No lane may exit before both barriers, including partial edge groups.
    GroupMemoryBarrierWithGroupSync();
    if (!valid) return;
    uint plus = directionVotes & 255u, minus = directionVotes >> 8;
    uint winner = plus > minus ? 1u : 256u;
    // Reject ties symmetrically when the frame order is reversed.
    if (plus == minus || max(plus, minus) < FX_PAN_SUPPORT) winner = 0;
    if (a != winner) trial.xy = local.xy;
    if (b != winner) trial.zw = local.zw;
    nextVectors[id] = cut ? CUT_MOTION.xxxx : trial;
}
#else
#ifdef FX_PAIRED_COARSE
[numthreads(4,4,1)]
#else
[numthreads(8,8,1)]
#endif
void estimate(uint2 id : SV_DispatchThreadID) {
    if (any(id >= (size + 3) / 4)) return;
#ifdef FX_AUTO_CUT
    // The search does not need input RGB. Slot t0 holds the per-pair flag.
    [branch] if (imageA[uint2(0, 0)].x != 0) {
        nextVectors[id] = CUT_MOTION;
        return;
    }
#endif
    float2 p = min(id * 4.0 + 1.5, float2(size) - 1);
    float4 prior = 0;
    if (!coarsest) prior = 2 * consistentPrior((p + 0.5) * 0.5 - 0.5);
#ifdef FX_PAIRED_COARSE
    float4 local;
    nextVectors[id] = pairedCoarse(p, local);
#elif defined(FX_PROBE_GATES)
    gateEstimate(id, p, prior);
#elif defined(FX_PROBE_DUAL)
#ifdef FX_PROBE_REUSE
    float2 runner;
    float unused;
    float2 best = search(p, prior.xy, false, runner, unused);
    uint edge = max(size.x, size.y);
    float2 other = best;
    if (!coarsest && edge > FX_PROBE_REUSE / 2 && edge <= FX_PROBE_REUSE)
        other = runner;
    else if (edge > FX_PROBE_REUSE)
        other = alternateMotion(id, p, prior.xy, best);
    nextVectors[id] = float4(best, other);
#else
    float2 best = search(p, prior.xy, false);
    nextVectors[id] = float4(best, alternateMotion(id, p, prior.xy, best));
#endif
#elif defined(FX_FINE_GRID) && defined(FX_PROBE_COARSE)
    // Each 2x2 group of fine cells shares its nearest coarse vector.
    nextVectors[id] = 2 * vectors[id / 2];
#else
    nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));
#endif
}

#endif

float difference(float3 a, float3 b) {
#ifdef FX_HDR
    float3 d = saturate(abs(contrast(a) - contrast(b)));
#else
    float3 d = abs(a - b);
#endif
    return max(d.r, max(d.g, d.b));
}

bool outside(float2 p) {
    return any(p < 0) || any(p > float2(size) - 1);
}

float2 motion(float2 p, bool reverse) {
#ifdef FX_HALF_FLOW
    // Interpolate geometry on the half-size grid, in full-size pixel units.
    float4 v = 2 * atGrid((p + 0.5) * 0.5 - 0.5);
#else
    float4 v = atGrid(p);
#endif
    return reverse ? v.zw : v.xy;
}

float3 colorAt(float2 p, bool reverse) {
    float2 uv = (p + 0.5) / size;
#ifdef FX_HDR
    // Hardware spatial filtering is in the supplied texture encoding.
    // Decode each sample before temporal interpolation or trajectory repair.
    return linearLight(reverse ? imageB.SampleLevel(linearClamp, uv, 0).rgb
                               : imageA.SampleLevel(linearClamp, uv, 0).rgb);
#else
    return reverse ? imageB.SampleLevel(linearClamp, uv, 0).rgb
                   : imageA.SampleLevel(linearClamp, uv, 0).rgb;
#endif
}

struct Candidate {
    float4 f0;
    float4 f1;
    float3 rgb;
#ifdef FX_PAIR_HUD
    float2 samplePos;
#endif
    float2 opposite;
#ifdef FX_PAIR_HUD
    float2 repairMix; // other endpoint on own trajectory, then same endpoint from the other trajectory
#endif
};

// Timed pure flow uses weights 121 and 122 for the first phase.
// x = distance from A, y = distance from B, both in units of the frame gap.
#ifdef FX_TIMED_PAIR
// Per-thread state, set before each inlined evaluation of the paired shader.
static float2 PHASE;
#elif defined(FX_TIMED)
#define PHASE weights[30].yz
#else
#define PHASE float2(0.5, 0.5)
#endif

Candidate warp(float2 p, bool reverse) {
    float distanceToSource = reverse ? PHASE.y : PHASE.x;
    // The opposite field points towards this source. Start there so an
    // edge moving across p need not start on the same layer in both frames.
#if defined(FX_HALF_FLOW) && defined(FX_TIMED)
    // Keep the sampled coordinates identical in the single, paired and RGB
    // variants. A contracted multiply-add can cross a sampler texel boundary.
    precise float2 start = p + distanceToSource * motion(p, !reverse);
    float2 initial = motion(start, reverse);
    precise float2 next = p - distanceToSource * initial;
#else
    float2 start = p + distanceToSource * motion(p, !reverse);
    float2 initial = motion(start, reverse);
    float2 next = p - distanceToSource * initial;
#endif
#ifdef FX_HALF_FLOW
    // Use a single correction on the coarser grid. The initial forward /
    // backward discrepancy estimates the miss for the existing fallback.
    float2 q = next;
    float miss = length(start - next);
#else
    float2 q = p - distanceToSource * motion(next, reverse);
    float2 v = motion(q, reverse);
    // Refinement can jump from a fast silhouette to the slower background.
    // Keep the longer trajectory only if it starts inside the source and
    // its squared trajectory error is within one pixel squared of the final fit.
    float2 firstError = start - next;
    float2 lastError = q + distanceToSource * v - p;
    if (!outside(start) && length(start - p) > length(q - p) + 1 &&
        dot(firstError, firstError) <= dot(lastError, lastError) + 1) {
        q = start;
        v = initial;
    }
    float2 end = q + v;
    float2 back = motion(end, !reverse);
#endif
    Candidate c;
    float2 samplePos = q;
#if defined(FX_FLOW_ONLY) || defined(FX_PROBE_BLEND)
    // Blend the bilinear phase with smoothstep on moving surfaces. Keep the
    // same two texels per axis and reflect the adjusted position as a pair.
    float2 f = frac(q);
    samplePos += 0.6 * saturate(0.25 * length(q - p)) * f * (1 - f) * (2 * f - 1);
#endif
#ifdef FX_TIMED
    // Solve p = (1-t)*A + t*B for the opposite endpoint.
    float other = reverse ? PHASE.x : PHASE.y;
    c.opposite = p + (p - samplePos) * (other / distanceToSource);
#else
    c.opposite = 2 * p - samplePos;
#endif
#ifdef FX_PAIR_HUD
    c.repairMix = 0;
    c.samplePos = samplePos;
#endif
    c.rgb = colorAt(samplePos, reverse);
#ifdef FX_HALF_FLOW
    // Only the pure-flow composer consumes these candidates.
    c.f0 = float4(0, 0, min(miss, 4), 0);
    c.f1 = float4(0, 0, 0, outside(q));
#else
    c.f0 = float4(difference(c.rgb, colorAt(end, !reverse)),
                  min(length(v + back) / (1 + 0.1 * length(v)), 4),
                  min(length(q + v * distanceToSource - p), 4), min(length(v) / 16, 4));
    c.f1 = float4(outside(end), 0, 0, outside(q));
#endif
    return c;
}

// At t=0.5 a constant-velocity trajectory has endpoints q and 2*p-q.
// Each independent warp suggests one such trajectory. Only correct the
// weaker side if the better pair also beats the original color agreement.
float repairWeight(float error, float otherError, float disagreement) {
    float margin = min(otherError, disagreement) - error;
    // A 1/16 color advantage is enough to favor the better trajectory.
    // Fade the correction when even the better match is unreliable.
#ifdef FX_CUSTOM_PHASES
    float weight = saturate(16 * margin) * saturate(1 - 3 * error);
    // Beyond the outermost fixed 6x phase, converge to the nearest
    // unmodified warp. Otherwise repair can leak B even as t tends to 0.
    return weight * saturate(6 * min(PHASE.x, PHASE.y));
#else
    return saturate(16 * margin) * saturate(1 - 3 * error);
#endif
}

#if (defined(FX_FLOW_ONLY) || defined(FX_PROBE_BLEND)) && !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)
#define FX_STANDARD_FLOW
#endif

float2 repairPair(inout Candidate a, inout Candidate b, float delta) {
    float3 fromA = colorAt(a.opposite, true);
    float3 fromB = colorAt(b.opposite, false);
    float mismatch = difference(a.rgb, b.rgb);
    // A clamped sample must never provide evidence for a replacement.
    float errA = (a.f1.w > 0 || outside(a.opposite)) ? 1 : difference(a.rgb, fromA);
    float errB = (b.f1.w > 0 || outside(b.opposite)) ? 1 : difference(b.rgb, fromB);
#ifdef FX_STANDARD_FLOW
    float replaceA = repairWeight(errB, errA, mismatch);
    float replaceB = repairWeight(errA, errB, mismatch);
    // A donor trajectory can match the color of a different surface.
    // Discount misses beyond one pixel unless either endpoint match or
    // the stationary samples already agree (including fixed HUD strokes).
    float uncertainty = saturate(16 * min(delta, min(errA, errB)) - 0.25);
    replaceA *= 1 - uncertainty * saturate(0.25 * b.f0.z - 0.25);
    replaceB *= 1 - uncertainty * saturate(0.25 * a.f0.z - 0.25);
#ifdef FX_PAIR_HUD
    a.repairMix.y = replaceA;
    b.repairMix.y = replaceB;
#endif
    a.rgb = lerp(a.rgb, fromB, replaceA);
    b.rgb = lerp(b.rgb, fromA, replaceB);
#else
#ifdef FX_PAIR_HUD
    a.repairMix.y = repairWeight(errB, errA, mismatch);
    b.repairMix.y = repairWeight(errA, errB, mismatch);
    a.rgb = lerp(a.rgb, fromB, a.repairMix.y);
    b.rgb = lerp(b.rgb, fromA, b.repairMix.y);
#else
    a.rgb = lerp(a.rgb, fromB, repairWeight(errB, errA, mismatch));
    b.rgb = lerp(b.rgb, fromA, repairWeight(errA, errB, mismatch));
#endif
#endif
    // Reuse both opposite samples after repair. At the frame edge these
    // measure agreement with the clamped colors, not geometric visibility.
    float2 residual = float2(difference(a.rgb, fromA), difference(b.rgb, fromB));
#if defined(FX_FLOW_ONLY) || defined(FX_PROBE_BLEND)
    // Use both ends of each trajectory when the repaired warps disagree.
    // Keep the pre-blend residual for scoring. Error 1 also marks clamped
    // samples, which must not feed color back into the visible image.
    float support = 0.05 + 0.25 * saturate(4 * difference(a.rgb, b.rgb));
#ifdef FX_CUSTOM_PHASES
    support *= saturate(6 * min(PHASE.x, PHASE.y));
#endif
#ifdef FX_PAIR_HUD
    a.repairMix.x = errA < 1 ? support : 0;
    b.repairMix.x = errB < 1 ? support : 0;
    a.rgb = lerp(a.rgb, fromA, a.repairMix.x);
    b.rgb = lerp(b.rgb, fromB, b.repairMix.x);
#else
    a.rgb = lerp(a.rgb, fromA, errA < 1 ? support : 0);
    b.rgb = lerp(b.rgb, fromB, errB < 1 ? support : 0);
#endif
#endif
    return residual;
}

// Protect fixed near-white strokes. Matching a single pixel would also
// lock moving, repeated textures to the screen during a camera pan.
bool nearWhite(float3 a, float3 b) {
    // Allow the background to differ slightly behind antialiased glyphs.
#ifdef FX_HDR
    // Bright specular surfaces can have very similar bounded contrast.
    return all(min(a,b) >= 0.85) && all(abs(a-b) < 0.04);
#else
    return all(min(a,b) >= 0.85) && difference(a,b) < 0.125;
#endif
}

bool stableWhite(int2 p) {
    if (any(p < 0) || any(p >= int2(size))) return false;
    // Require a brighter anchor so that pale moving grids remain eligible.
#ifdef FX_HDR
    return all(min(imageA[p].rgb, imageB[p].rgb) >= (isPQ() ? 0.48 : 0.95));
#else
    return all(min(imageA[p].rgb, imageB[p].rgb) >= 0.95);
#endif
}

#ifdef FX_STANDARD_FLOW
// A one-pixel reticle may have no matching neighbour. Require stable, bright
// ink and rule out repeated patterns that align after a camera pan.
bool colorStroke(uint2 p, float3 left, float3 right, float delta) {
#ifdef FX_HDR
    if (any(abs(left-right) > 0.04)) return false;
#endif
    [branch] if (delta <= 0.004) {
        float3 ink = (left + right) * 0.5;
        float hi = max(ink.r, max(ink.g, ink.b));
        float lo = min(ink.r, min(ink.g, ink.b));
        [branch] if (hi >= 0.875 && hi - lo >= 0.60) {
            float4 flow = atGrid(p);
            float forward = difference(left, colorAt(p + flow.xy, true));
            float backward = difference(right, colorAt(p + flow.zw, false));
            return max(forward, backward) > 0.12;
        }
    }
    return false;
}
#endif

#ifdef FX_PAIR_HUD
// Fixed game HUD is often already baked into both endpoints. Protect
// screen-space edges rather than only near-white and saturated ink, and
// suppress the same ink when the motion field transports it elsewhere.
// Compare in a bounded perceptual domain, including PQ code and scRGB.
float3 hudSample(int2 p, bool reverse) {
    p = clamp(p, int2(0, 0), int2(size) - 1);
    float3 value = reverse ? imageB[p].rgb : imageA[p].rgb;
#ifdef FX_HDR
    if (!isPQ()) value = contrast(value);
#endif
    return value;
}

float hudMagnitude(float3 v) {
    v = abs(v);
    return max(v.r, max(v.g, v.b));
}

float hudEdge(float2 position) {
    if (outside(position)) return 0;
    int2 p = int2(round(position));
    float3 centerA = hudSample(p, false), centerB = hudSample(p, true);
    float temporal = hudMagnitude(centerA - centerB);
    // Stable contrast edges survive the pan even over translucent UI.
    // A large unwarped color mismatch is evidence against fixed ink.
    [branch] if (temporal > 0.12) return 0;
    float evidence = 0;
    [unroll] for (int axis = 0; axis < 4; ++axis) {
        int2 offset = axis == 0 ? int2(1, 0) : axis == 1 ? int2(-1, 0) : axis == 2 ? int2(0, 1) : int2(0, -1);
        float3 edgeA = centerA - hudSample(p + offset, false);
        float3 edgeB = centerB - hudSample(p + offset, true);
        // Same position, same direction, and similar spatial edge in both
        // source images. A single matching pixel is not sufficient.
        float strength = min(hudMagnitude(edgeA), hudMagnitude(edgeB));
        float disagreement = hudMagnitude(edgeA - edgeB);
        evidence = max(evidence, strength - 1.4 * disagreement - 0.65 * temporal);
    }
    return saturate((evidence - 0.045) * 12.0);
}

// Match a compact, similarly colored stroke at a hypothesized independent
// displacement. Comparing signed high-pass signals avoids locking a flat
// background or declaring a matching pixel to be a widget.
static const uint HUD_TILE = 12;

// Compute the nonzero support of the exact stationary-edge test once per
// frame pair. An 8x8 tile occupies two FP16 texels (one exact 8-bit row per
// lane). Fusion only re-evaluates the original shader where support exists.
groupshared uint edgeRows[8];
[numthreads(8, 8, 1)] void hudEdgeMap(uint2 group : SV_GroupID, uint2 local : SV_GroupThreadID,
                                      uint lane : SV_GroupIndex) {
    if (local.x == 0) edgeRows[local.y] = 0;
    GroupMemoryBarrierWithGroupSync();
    uint2 pixel = group * 8 + local;
    // Copy the small motion/state region from the completed spread texture.
    // The support atlas is a separate UAV so each pass has one writer and
    // the existing scratch state transition remains valid.
    uint tw, th;
    vectors.GetDimensions(tw, th);
    if (all(pixel < uint2(tw, th))) nextVectors[pixel] = vectors.Load(int3(pixel, 0));
    if (all(pixel < size) && hudEdge(float2(pixel)) > 0.0) InterlockedOr(edgeRows[local.y], 1u << local.x);
    GroupMemoryBarrierWithGroupSync();
    if (lane < 2) {
        uint k = lane * 4;
        nextVectors[uint2(group.x * 2 + lane, group.y + (size.y + HUD_TILE - 1) / HUD_TILE)] =
            float4(edgeRows[k], edgeRows[k + 1], edgeRows[k + 2], edgeRows[k + 3]);
    }
} float hudFixedEdge(float2 p) {
    if (outside(p)) return 0;
    uint2 pixel = uint2(round(p));
    uint2 tile = pixel / 8, local = pixel % 8;
    float4 e = hudMotion.Load(int3(tile.x * 2 + local.y / 4, tile.y + (size.y + HUD_TILE - 1) / HUD_TILE, 0));
    if ((uint(e[local.y % 4]) & (1u << local.x)) == 0) return 0;
    return hudEdge(p);
}

float3 hudColor(float2 p, bool reverse) {
    float2 uv = (p + 0.5) / size;
    float3 c = reverse ? imageB.SampleLevel(linearClamp, uv, 0).rgb : imageA.SampleLevel(linearClamp, uv, 0).rgb;
#ifdef FX_HDR
    if (!isPQ()) c = contrast(c);
#endif
    return c;
}

float inkValue(float3 c) {
    float hi = max(c.r, max(c.g, c.b)), lo = min(c.r, min(c.g, c.b));
#ifdef FX_HDR
    const float threshold = 0.46;
    const float chroma = 0.006;
#else
    const float threshold = 0.70;
    const float chroma = 0.080;
#endif
    return saturate((lo - threshold) * 18) * saturate(1 - (hi - lo) / chroma);
}

struct HudPattern {
    float3 value[25];
    float ink[25];
};

float patternCost(HudPattern pattern, float2 p, float2 d, bool reverse) {
    if (outside(p + d)) return 4;
    float err = 0, den = 0;
    [unroll] for (uint i = 0; i < 25; ++i) {
        float2 offset = (float2(i % 5, i / 5) - 2) * 4;
        float3 q = hudColor(p + offset + d, !reverse);
        float a = pattern.ink[i], b = inkValue(q);
        // Compare the white-ink occupancy itself, not the changing
        // world behind a text label or button. Missing and extra ink
        // both contribute; an all-white tile cannot win by itself.
        float strength = max(a, b);
        err += abs(a - b) + 0.45 * strength * hudMagnitude(q - pattern.value[i]);
        den += strength;
    }
    return err / max(den, 0.5);
}

[numthreads(8, 8, 1)] void hudMotionTiles(uint2 id : SV_DispatchThreadID) {
    uint tileWidth = (size.x + HUD_TILE - 1) / HUD_TILE;
    uint tileHeight = (size.y + HUD_TILE - 1) / HUD_TILE;
    if (id.x >= 2 * tileWidth || id.y >= tileHeight) return;
    bool reverse = id.x >= tileWidth;
    uint2 cell = uint2(id.x % tileWidth, id.y);
    float2 p = min(float2(cell) * HUD_TILE + (HUD_TILE - 1) * 0.5, size - 1);
#ifdef FX_AUTO_CUT
    if (motion(p, reverse).x >= CUT_MOTION) {
        nextVectors[id] = 0;
        return;
    }
#endif
    HudPattern pattern;
    float3 lo = 10, hi = -10;
    float ink = 0;
    [unroll] for (uint i = 0; i < 25; ++i) {
        float2 q = p + (float2(i % 5, i / 5) - 2) * 4;
        pattern.value[i] = hudColor(q, reverse);
        lo = min(lo, pattern.value[i]);
        hi = max(hi, pattern.value[i]);
        float w = inkValue(pattern.value[i]);
        ink += w;
        pattern.ink[i] = w;
    }
    float structure = hudMagnitude(hi - lo);
    if (ink < 0.65 || ink > 23.0 || structure < 0.045) {
        nextVectors[id] = 0;
        return;
    }
    float2 v = motion(p, reverse);
    float cost = patternCost(pattern, p, v, reverse), baseCost = cost;
    float2 best = v;
    float trial = patternCost(pattern, p, 0, reverse);
    if (trial < cost) {
        best = 0;
        cost = trial;
    }
    // Independently track compact high-contrast shapes. The scene flow is
    // only one hypothesis: the overlay can move at a different velocity.
    const float matchLimit = 0.32;
    [branch] if (cost > 0.004) {
        [loop] for (int y = -2; y <= 2; ++y) {
            [loop] for (int x = -2; x <= 2; ++x) {
                if (x == 0 && y == 0) continue;
                float2 d = float2(x, y) * 8;
                float c = patternCost(pattern, p, d, reverse) + 0.00012 * length(d);
                if (c < cost) {
                    cost = c;
                    best = d;
                }
            }
        }
        float2 coarse = best;
        [loop] for (int y = -1; y <= 1; ++y) {
            [loop] for (int x = -1; x <= 1; ++x) {
                if (x == 0 && y == 0) continue;
                float2 d = coarse + float2(x, y) * 3;
                float c = patternCost(pattern, p, d, reverse);
                if (c < cost) {
                    cost = c;
                    best = d;
                }
            }
        }
        coarse = best;
        [loop] for (int y = -1; y <= 1; ++y) {
            [loop] for (int x = -1; x <= 1; ++x) {
                if (x == 0 && y == 0) continue;
                float2 d = coarse + float2(x, y);
                float c = patternCost(pattern, p, d, reverse);
                if (c < cost) {
                    cost = c;
                    best = d;
                }
            }
        }
    }
    // Strong, truly matching ink is useful even when its independent
    // motion agrees with the nearby geometry. Ambiguous scene texture is
    // rejected by the temporal match and reverse agreement in composition.
    float confidence = saturate((matchLimit - cost) / matchLimit) * saturate(ink / 2);
    // Match contrast across A and B against the same patch, with an
    // occupancy-specific cost. Nearest exact shapes remain eligible.
    confidence *= max(saturate((baseCost - cost) * 5), saturate((0.13 - cost) * 10));
    // The fourth component is reserved for positively confirmed rigid shapes.
    nextVectors[id] = float4(best, confidence, 0);
}

static const uint COMPONENT_TILE = 80;
groupshared int2 componentLoA, componentHiA, componentLoB, componentHiB;
groupshared uint componentCountA, componentCountB, componentCoarseA, componentCoarseB;
groupshared uint componentMismatch[9], componentUnion[9];

bool componentInk(int2 p, bool reverse) {
    if (any(p < 0) || any(p >= int2(size))) return false;
    float3 c = hudSample(p, reverse);
    float hi = max(c.r, max(c.g, c.b)), lo = min(c.r, min(c.g, c.b));
#ifdef FX_HDR
    return lo >= 0.48 && hi - lo < 0.004;
#else
    return lo >= 0.78 && hi - lo < 0.035;
#endif
}

// Confirm a compact, uncut ink footprint by its whole two-frame
// silhouette. This is a separate per-pair estimate; no previous HUD image or
// hidden alpha layer is fabricated. A pixel-snapped shape can be transferred
// at an integer displacement without blurring its rasterized text.
[numthreads(8, 8, 1)] void hudComponents(uint2 group : SV_GroupID, uint lane : SV_GroupIndex) {
    int2 center = int2(group) * COMPONENT_TILE + COMPONENT_TILE / 2;
    int2 begin = max(0, center - 96), end = min(int2(size), center + 96);
    if (lane == 0) {
        componentLoA = componentLoB = int2(size);
        componentHiA = componentHiB = -1;
        componentCountA = componentCountB = componentCoarseA = componentCoarseB = 0;
    }
    if (lane < 9) {
        componentMismatch[lane] = 0;
        componentUnion[lane] = 0;
    }
    GroupMemoryBarrierWithGroupSync();
    int2 coarseSpan = (end - begin + 7) / 8;
    uint coarse0 = 0, coarse1 = 0;
    for (uint i = lane; i < uint(coarseSpan.x * coarseSpan.y); i += 64) {
        int2 q = begin + 8 * int2(i % coarseSpan.x, i / coarseSpan.x);
        coarse0 += componentInk(q, false);
        coarse1 += componentInk(q, true);
    }
    if (coarse0) InterlockedAdd(componentCoarseA, coarse0);
    if (coarse1) InterlockedAdd(componentCoarseB, coarse1);
    GroupMemoryBarrierWithGroupSync();
    if (componentCoarseA < 2 || componentCoarseB < 2) {
        if (lane == 0) {
            nextVectors[uint2(group.x * 2, group.y)] = 0;
            nextVectors[uint2(group.x * 2 + 1, group.y)] = 0;
        }
        return;
    }
    int2 l0 = int2(size), l1 = int2(size), h0 = -1, h1 = -1;
    uint n0 = 0, n1 = 0;
    int2 span = (end - begin + 1) / 2;
    for (uint i = lane; i < uint(span.x * span.y); i += 64) {
        int2 q = begin + 2 * int2(i % span.x, i / span.x);
        if (componentInk(q, false)) {
            l0 = min(l0, q);
            h0 = max(h0, q);
            ++n0;
        }
        if (componentInk(q, true)) {
            l1 = min(l1, q);
            h1 = max(h1, q);
            ++n1;
        }
    }
    if (n0) {
        InterlockedMin(componentLoA.x, l0.x);
        InterlockedMin(componentLoA.y, l0.y);
        InterlockedMax(componentHiA.x, h0.x);
        InterlockedMax(componentHiA.y, h0.y);
        InterlockedAdd(componentCountA, n0);
    }
    if (n1) {
        InterlockedMin(componentLoB.x, l1.x);
        InterlockedMin(componentLoB.y, l1.y);
        InterlockedMax(componentHiB.x, h1.x);
        InterlockedMax(componentHiB.y, h1.y);
        InterlockedAdd(componentCountB, n1);
    }
    GroupMemoryBarrierWithGroupSync();
    int2 aSize = componentHiA - componentLoA, bSize = componentHiB - componentLoB;
    bool valid = componentCountA >= 16 && componentCountB >= 16 && all(aSize >= 6) && all(bSize >= 6) &&
                 all(aSize <= 145) && all(bSize <= 145) && all(abs(aSize - bSize) <= 4) &&
                 all(componentLoA > begin + 3) && all(componentLoB > begin + 3) && all(componentHiA < end - 4) &&
                 all(componentHiB < end - 4) &&
                 abs(float(componentCountA) - float(componentCountB)) < 0.20 * max(componentCountA, componentCountB);
    if (!valid) {
        if (lane == 0) {
            nextVectors[uint2(group.x * 2, group.y)] = 0;
            nextVectors[uint2(group.x * 2 + 1, group.y)] = 0;
        }
        return;
    }
    int2 base = componentLoB - componentLoA;
    int2 first = max(0, componentLoA - 3), last = min(int2(size) - 1, componentHiA + 3);
    int2 shape = last - first + 1;
    // Each candidate sees the entire footprint including its dark holes
    // and immediate non-ink rim, not a single white-pixel match.
    [loop] for (uint k = 0; k < 9; ++k) {
        int2 d = base + int2(k % 3, k / 3) - 1;
        uint mismatch = 0, united = 0;
        for (uint i = lane; i < uint(shape.x * shape.y); i += 64) {
            int2 q = first + int2(i % shape.x, i / shape.x);
            bool a = componentInk(q, false), b = componentInk(q + d, true);
            mismatch += a != b;
            united += a || b;
        }
        InterlockedAdd(componentMismatch[k], mismatch);
        InterlockedAdd(componentUnion[k], united);
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane == 0) {
        float best = 1;
        uint chosen = 4;
        [unroll] for (uint k = 0; k < 9; ++k) {
            float c = float(componentMismatch[k]) / max(1u, componentUnion[k]);
            if (c < best) {
                best = c;
                chosen = k;
            }
        }
        // Strict matching keeps natural highlights or unrelated text out.
        float confidence = saturate((0.12 - best) * 11);
        nextVectors[uint2(group.x * 2, group.y)] = float4(componentLoA, componentHiA);
        nextVectors[uint2(group.x * 2 + 1, group.y)] =
            float4(base + int2(chosen % 3, chosen / 3) - 1, confidence, best);
    }
}

// The UI may change selection state without any real movement of text.
// Match oriented luminance edges in both original frames even when their
// amplitudes change. Restrict this event path to a mainly flat, stationary
// canvas with reciprocal local contrast changes; a moving image or object
// is not identified as a state change from brightness alone.
static const uint HUD_STATE_TILE = 64;
groupshared uint stateLocal[5];

float stateLuma(int2 p, bool reverse) {
    float3 c = hudSample(p, reverse);
#ifdef FX_HDR
    return dot(c, float3(0.2627, 0.6780, 0.0593));
#else
    return dot(c, float3(0.299, 0.587, 0.114));
#endif
}

[numthreads(16, 16, 1)] void hudStateTiles(uint2 group : SV_GroupID, uint2 local : SV_GroupThreadID,
                                           uint lane : SV_GroupIndex) {
    int2 p = int2(group * HUD_STATE_TILE + local * 4);
    uint2 dst = uint2(group.x * 2, group.y);
    if (luma.Load(int3(0, 0, 0)).y == 0) {
        if (lane == 0) {
            nextVectors[dst] = 0;
            nextVectors[dst + uint2(1, 0)] = 0;
        }
        return;
    }
    if (lane < 5) stateLocal[lane] = 0;
    GroupMemoryBarrierWithGroupSync();
    if (all(p < int2(size))) {
        float3 a = hudSample(p, false), b = hudSample(p, true);
        float delta = hudMagnitude(a - b);
        float2 ga = float2(stateLuma(p + int2(1, 0), false) - stateLuma(p - int2(1, 0), false),
                           stateLuma(p + int2(0, 1), false) - stateLuma(p - int2(0, 1), false));
        float2 gb = float2(stateLuma(p + int2(1, 0), true) - stateLuma(p - int2(1, 0), true),
                           stateLuma(p + int2(0, 1), true) - stateLuma(p - int2(0, 1), true));
        float ma = length(ga), mb = length(gb);
        if (delta < 0.012 && ma < 0.012 && mb < 0.012) InterlockedAdd(stateLocal[1], 1);
        if (delta > 0.025) {
            InterlockedAdd(stateLocal[0], 1);
            if (max(ma, mb) > 0.025) {
                InterlockedAdd(stateLocal[2], 1);
                if (min(ma, mb) > 0.025 && dot(ga, gb) > 0.87 * ma * mb && abs(ma - mb) > 0.02) {
                    if (mb > ma)
                        InterlockedAdd(stateLocal[3], 1);
                    else
                        InterlockedAdd(stateLocal[4], 1);
                }
            }
        }
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane == 0) {
        nextVectors[dst] = float4(stateLocal[0], stateLocal[1], stateLocal[2], stateLocal[3]);
        nextVectors[dst + uint2(1, 0)] = float4(stateLocal[4], 0, 0, 0);
    }
}

groupshared uint stateGlobal[5];
groupshared uint stateMinX, stateMinY, stateMaxX, stateMaxY;
groupshared uint localMinX, localMinY, localMaxX, localMaxY;
groupshared uint localSeeds, localInc, localDrop;
[numthreads(256, 1, 1)] void hudStateRegion(uint lane : SV_GroupIndex) {
    if (luma.Load(int3(0, 0, 0)).y == 0) {
        if (lane == 0) nextVectors[uint2(0, 0)] = -1;
        return;
    }
    if (lane < 5) stateGlobal[lane] = 0;
    if (lane == 0) {
        stateMinX = stateMinY = 0xffffffff;
        stateMaxX = stateMaxY = 0;
        localMinX = localMinY = 0xffffffff;
        localMaxX = localMaxY = 0;
        localSeeds = localInc = localDrop = 0;
    }
    GroupMemoryBarrierWithGroupSync();
    uint width, height;
    vectors.GetDimensions(width, height);
    width /= 2;
    uint4 total = 0;
    uint dec = 0;
    uint2 lo = uint2(0xffffffff, 0xffffffff), hi = 0;
    uint2 nearLo = uint2(0xffffffff, 0xffffffff), nearHi = 0;
    uint seeds = 0, nearInc = 0, nearDrop = 0;
    for (uint i = lane; i < width * height; i += 256) {
        uint2 at = uint2(i % width, i / width);
        uint4 a = uint4(vectors.Load(int3(at.x * 2, at.y, 0)));
        uint b = uint(vectors.Load(int3(at.x * 2 + 1, at.y, 0)).x);
        total += a;
        dec += b;
        // Sparse monitor updates or one noisy sample do not extend the
        // selected region across the screen.
        if (a.x >= 8) {
            lo = min(lo, at);
            hi = max(hi, at);
        }
        // A discrete selected bar can lie over a live scene. Its changed
        // tiles contain dense co-located contours, not isolated world noise.
        // Use strong local evidence instead of loosening the full-canvas test.
        if (a.x >= 160 && a.w + b >= 16 && a.w + b >= 0.20 * a.z) {
            nearLo = min(nearLo, at);
            nearHi = max(nearHi, at);
            ++seeds;
            nearInc += a.w;
            nearDrop += b;
        }
    }
    if (total.x) InterlockedAdd(stateGlobal[0], total.x);
    if (total.y) InterlockedAdd(stateGlobal[1], total.y);
    if (total.z) InterlockedAdd(stateGlobal[2], total.z);
    if (total.w) InterlockedAdd(stateGlobal[3], total.w);
    if (dec) InterlockedAdd(stateGlobal[4], dec);
    if (lo.x != 0xffffffff) {
        InterlockedMin(stateMinX, lo.x);
        InterlockedMin(stateMinY, lo.y);
        InterlockedMax(stateMaxX, hi.x);
        InterlockedMax(stateMaxY, hi.y);
    }
    if (seeds) {
        InterlockedAdd(localSeeds, seeds);
        InterlockedAdd(localInc, nearInc);
        InterlockedAdd(localDrop, nearDrop);
        InterlockedMin(localMinX, nearLo.x);
        InterlockedMin(localMinY, nearLo.y);
        InterlockedMax(localMaxX, nearHi.x);
        InterlockedMax(localMaxY, nearHi.y);
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane == 0) {
        float count = float(((size.x + 3) / 4) * ((size.y + 3) / 4));
        float changed = stateGlobal[0], flat = stateGlobal[1], edges = stateGlobal[2];
        float inc = stateGlobal[3], drop = stateGlobal[4];
        bool valid = flat >= 0.90 * count && changed >= 0.001 * count && changed <= 0.08 * count &&
                     inc + drop >= 0.32 * edges && min(inc, drop) >= max(4.0, 0.0001 * count) &&
                     min(inc, drop) >= 0.2 * max(inc, drop) && stateMinX != 0xffffffff;
        if (valid) {
            uint area = (stateMaxX - stateMinX + 1) * (stateMaxY - stateMinY + 1);
            // A single concentrated transition is different from unrelated
            // moving regions spread through a scene. Leave them interpolated.
            valid = area * 256.0 < 0.12 * count && changed > 0.20 * area * 256.0;
        }
        float4 region = -1;
        if (valid) {
            region = float4(max(int2(stateMinX, stateMinY) * 64 - 128, 0),
                            min((int2(stateMaxX, stateMaxY) + 1) * 64 + 128, int2(size)));
        } else if (localSeeds >= 2 && min(localInc, localDrop) >= 16 &&
                   min(localInc, localDrop) >= 0.2 * max(localInc, localDrop)) {
            uint area = (localMaxX - localMinX + 1) * (localMaxY - localMinY + 1);
            // Reciprocal, densely grouped contrast changes are required.
            // Keep the actual compact glyph region, not distant scene motion.
            if (area <= max(24.0, 0.03 * width * height) && localSeeds >= 0.18 * area) {
                region = float4(max(int2(localMinX, localMinY) * 64 - 128, 0),
                                min((int2(localMaxX, localMaxY) + 1) * 64 + 128, int2(size)));
            }
        }
        nextVectors[uint2(0, 0)] = region;
    }
}

    [numthreads(8, 8, 1)] void hudSpread(uint2 id : SV_DispatchThreadID) {
    uint w, h;
    vectors.GetDimensions(w, h);
    if (any(id >= uint2(w, h))) return;
    const int halfWidth = int(w) / 2;
    int start = (int(id.x) >= halfWidth) ? halfWidth : 0;
    float4 best = vectors[id];
    [unroll] for (int y = -2; y <= 2; ++y) {
        [unroll] for (int x = -2; x <= 2; ++x) {
            int2 q = clamp(int2(id) + int2(x, y), int2(start, 0), int2(start + halfWidth - 1, h - 1));
            float4 v = vectors[q];
            v.z *= max(0.28, 1 - 0.17 * length(float2(x, y)));
            if (v.z > best.z) best = v;
        }
    }
    bool reverse = id.x >= uint(halfWidth);
    int2 local = int2(int(id.x) - start, int(id.y));
    float2 p = float2(local) * HUD_TILE + (HUD_TILE - 1) * 0.5;
    float4 eventRegion = imageA.Load(int3(0, 0, 0));
    if (eventRegion.x >= 0 && all(p >= eventRegion.xy) && all(p < eventRegion.zw)) {
        nextVectors[id] = float4(0, 0, 0, -1);
        return;
    }
    uint cw, ch;
    hudMotion.GetDimensions(cw, ch);
    int2 componentCell = int2(p) / int(COMPONENT_TILE);
    float componentScore = 0;
    [unroll] for (int y = -1; y <= 1; ++y) {
        [unroll] for (int x = -1; x <= 1; ++x) {
            int2 q = clamp(componentCell + int2(x, y), int2(0, 0), int2(cw / 2, ch) - 1);
            float4 box = hudMotion.Load(int3(q.x * 2, q.y, 0));
            float4 v = hudMotion.Load(int3(q.x * 2 + 1, q.y, 0));
            float2 shift = reverse ? v.xy : 0;
            if (v.z > 0.6 && v.z > componentScore && all(p >= box.xy + shift - 8) && all(p <= box.zw + shift + 8)) {
                componentScore = v.z;
                best = float4(reverse ? -v.xy : v.xy, v.z, 2);
            }
        }
    }
    nextVectors[id] = best;
}

float4 hudTileAt(float2 p, bool reverse) {
    uint tilesX = (size.x + HUD_TILE - 1) / HUD_TILE, tilesY = (size.y + HUD_TILE - 1) / HUD_TILE;
    if (outside(p)) return 0;
    int2 cell = clamp(int2(p) / int(HUD_TILE), int2(0, 0), int2(tilesX, tilesY) - 1);
    return hudMotion.Load(int3(cell + int2(reverse ? tilesX : 0, 0), 0));
}

float inkPixel(float2 p, bool reverse) {
    float3 center = hudColor(p, reverse);
    float bright = inkValue(center);
    [branch] if (bright > 0.82) return saturate(bright);
    // Preserve the dark interior of a key or glyph only when it is
    // bracketed by actual bright ink on two opposite sides.
    float a = min(inkValue(hudColor(p - float2(4, 0), reverse)), inkValue(hudColor(p + float2(4, 0), reverse)));
    float b = min(inkValue(hudColor(p - float2(0, 4), reverse)), inkValue(hudColor(p + float2(0, 4), reverse)));
    return saturate(max(bright, max(a, b) * 0.85));
}

float hudDonor(float2 p, bool reverse) {
    // The opaque body of a truly stationary glyph has an exact same-position
    // match in both source frames. It can still be transported by the
    // surrounding world's flow, even when a whole tile lacks enough ink.
    float4 v = hudTileAt(p, reverse);
    if (v.w < -0.5) return 1;
    float3 current = hudColor(p, reverse);
    float ink = inkValue(current);
    float edge = v.z < 0.08 ? hudFixedEdge(p) : 0;
    // The fixed contribution never exceeds the current ink strength; it
    // cannot improve a dominant exact edge or non-neutral pixel.
    [branch] if (v.z < 0.08 && ink <= edge) return edge;
    float3 other = hudColor(p, !reverse);
    float fixed = min(ink, inkValue(other)) * saturate(1 - hudMagnitude(current - other) * 45);
    // Matching a period of a moving wall at the same position is not enough.
    // Look for independent world motion crossing an otherwise exact stroke.
    [branch] if (fixed > 0.12) {
        float2 v = motion(p, reverse);
        float2 v0 = motion(p + float2(8, 0), reverse), v1 = motion(p - float2(8, 0), reverse);
        float2 v2 = motion(p + float2(0, 8), reverse), v3 = motion(p - float2(0, 8), reverse);
        if (length(v0) > length(v)) v = v0;
        if (length(v1) > length(v)) v = v1;
        if (length(v2) > length(v)) v = v2;
        if (length(v3) > length(v)) v = v3;
        float changed = hudMagnitude(current - hudColor(p + v, !reverse)) - hudMagnitude(current - other);
        fixed *= saturate((changed - 0.012) * 15) * saturate(length(v) * 0.25);
    }
    if (v.z < 0.08) return max(fixed, edge);
    float4 r = hudTileAt(p + v.xy, !reverse);
    float consistency = saturate(1 - length(v.xy + r.xy) / 5);
    if (r.z > 0.05) v.z *= max(0.35, consistency);
    float3 d = hudColor(p + v.xy, !reverse);
    float same = saturate(1 - hudMagnitude(current - d) * 10);
    float found = max(fixed, inkPixel(p, reverse) * saturate(v.z * 3.5) * max(0.5, same));
    return found > 0.12 ? found : max(found, hudFixedEdge(p));
}

float hudProjected(float2 p, float2 displacement, float confidence, bool snapped, out float3 color) {
    color = 0;
    if (confidence < 0.08) return 0;
    float2 shift = snapped ? round(PHASE.x * displacement) : PHASE.x * displacement;
    float2 q = p - shift, r = p - shift + displacement;
    if (outside(q) || outside(r)) return 0;
    float4 a = hudTileAt(q, false), b = hudTileAt(r, true);
    float agree = saturate(1 - 0.12 * min(length(a.xy - displacement), length(b.xy + displacement)));
    float3 c = hudColor(q, false), d = hudColor(r, true);
    float err = hudMagnitude(c - d);
    float mask = min(inkPixel(q, false), inkPixel(r, true));
    if (snapped) mask = max(mask, saturate(1 - err * 35));
#ifdef FX_HDR
    float same = saturate(1 - err * 22);
#else
    float same = saturate(1 - err * 12);
#endif
    confidence = saturate(confidence * 4.0) * max(agree, 0.5) * mask * same;
    color = colorAt(q, false) * PHASE.y + colorAt(r, true) * PHASE.x;
    return confidence;
}
#endif

float2 candidates(uint2 p, out Candidate a, out Candidate b, out float3 raw) {
    a = warp(p, false);
    b = warp(p, true);
#ifndef FX_STANDARD_FLOW
    // Preserve the original sample order for model and low-cost variants.
    float2 residual = repairPair(a, b, 0);
#endif
    float3 left = imageA[p].rgb;
    float3 right = imageB[p].rgb;
#ifdef FX_HDR
    left = linearLight(left);
    right = linearLight(right);
#endif
#ifdef FX_STANDARD_FLOW
    float2 residual = repairPair(a, b, difference(left, right));
#endif
#ifdef FX_TIMED
    raw = left * PHASE.y + right * PHASE.x;
#else
    raw = (left + right) * 0.5;
#endif
    a.f1.yz = float2(difference(a.rgb, b.rgb), difference(left, right));
    b.f1.yz = a.f1.yz;
#ifdef FX_STANDARD_FLOW
    [branch] if (colorStroke(p, left, right, a.f1.z)) {
        a.rgb = b.rgb = raw;
    }
#endif
    [branch] if (nearWhite(left, right)) {
        int2 q = int2(p);
        if (stableWhite(q + int2(1,0)) || stableWhite(q - int2(1,0)) ||
            stableWhite(q + int2(0,1)) || stableWhite(q - int2(0,1))) {
            // Mask both warped candidates in training and inference.
            a.f1.w = b.f1.w = 1;
            // Both candidates and the fallback now have the same color.
            a.rgb = b.rgb = raw;
            a.f1.y = b.f1.y = 0;
        }
    }
    return residual;
}

float hiddenScore(float4 h, int k) {
    float4 activation = 2.0 / (1.0 + exp(-2.0 * clamp(h, -10, 10))) - 1.0;
    return dot(activation, weights[27+k]);
}

float2 scores(Candidate a, Candidate b) {
    float2 result = weights[30].xx;
    [unroll] for (int k = 0; k < 3; ++k) {
        // The two colour differences are identical in both directions.
        // The last feature is zero for valid candidates. Mask invalid
        // scores after the shared evaluation, including the HUD case.
        float4 common = weights[24+k] + a.f1.y * weights[15+k] + a.f1.z * weights[18+k];
        float4 ha = common + a.f1.x * weights[12+k];
        float4 hb = common + b.f1.x * weights[12+k];
        [unroll] for (int i = 0; i < 4; ++i) {
            ha += a.f0[i] * weights[i*3+k];
            hb += b.f0[i] * weights[i*3+k];
        }
        result += float2(hiddenScore(ha, k), hiddenScore(hb, k));
    }
    return float2(a.f1.w > 0 ? -1e9 : result.x, b.f1.w > 0 ? -1e9 : result.y);
}

#ifdef FX_TIMED
// Distinct entry point prevents silently using a midpoint-only shader.
#define compose composeAt
#endif
#if defined(FX_TIMED_PAIR) || defined(FX_PACK_RGB)
float4 composeColor(uint2 id) {
#else
[numthreads(8,8,1)]
void compose(uint2 id : SV_DispatchThreadID) {
    if (any(id >= size)) return;
#endif
#if defined(FX_AUTO_CUT) && (!defined(FX_TIMED_PAIR) || defined(FX_PACK_RGB))
    // Reuse the initial warp sample. Half flow doubles the marker.
    // Hold A at the tie and choose the nearer endpoint otherwise.
    [branch] if (motion(id, false).x >= CUT_MOTION) {
        float4 endpoint = float4(PHASE.x <= 0.5 ? imageA[id].rgb : imageB[id].rgb, 1);
#if defined(FX_TIMED_PAIR) || defined(FX_PACK_RGB)
        return endpoint;
#else
        outputImage[id] = endpoint;
        return;
#endif
    }
#endif
#ifdef FX_PAIR_HUD
    // Selection is a discrete UI state, not a spatial motion of its text.
    // Keep the nearer original state in the confirmed event region only.
    [branch] if (hudTileAt(id, false).w < -0.5) {
        float4 endpoint = float4(PHASE.x < 0.5 ? imageA[id].rgb : imageB[id].rgb, 1);
#if defined(FX_TIMED_PAIR) || defined(FX_PACK_RGB)
        return endpoint;
#else
        outputImage[id] = endpoint;
        return;
#endif
    }
#endif
#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW) && !defined(FX_PACK_RGB) && !defined(FX_GROUP_FALLBACK)
    // With both sampled vectors zero, every refinement stays at this pixel.
    // Equal endpoint colors then make repair, HUD protection and fallback
    // identical for every phase. Do not infer stillness from color alone.
    float3 fixedColor = imageA[id].rgb;
    [branch] if (all(atGrid(id) == 0) && all(fixedColor == imageB[id].rgb)) {
#ifdef FX_TIMED_PAIR
        return float4(fixedColor, 1);
#else
        outputImage[id] = float4(fixedColor, 1);
        return;
#endif
    }
#endif
    Candidate a, b;
    float3 raw;
    float2 residual = candidates(id, a, b, raw);
#ifdef FX_TIMED
    float3 rgb = a.rgb * PHASE.y + b.rgb * PHASE.x;
#else
    float3 rgb = (a.rgb + b.rgb) * 0.5;
#endif
#ifdef FX_FLOW_ONLY
    // Blend absolute and relative residual contrast. The floor limits the
    // influence of quantization noise when both colors are a close match.
    float diff = residual.y - residual.x;
    float bias = 0.175 * (clamp(4 * diff, -1, 1) + diff / (residual.x + residual.y + 0.04));
#ifdef FX_TIMED
    // Bound the correction so neither source gets a negative coefficient.
    bias *= 2 * min(PHASE.x, PHASE.y);
#endif
    rgb += bias * (a.rgb - b.rgb);
    // Compatible endpoint predictions lie on opposite sides of the midpoint.
    // Reduce trust when the two paths disagree or either misses the midpoint.
#ifdef FX_TIMED
    float2 separation = 2 * (PHASE.x * (a.opposite - id) + PHASE.y * (b.opposite - id));
#else
    float2 separation = (a.opposite - id) + (b.opposite - id);
#endif
    float miss = max(max(a.f0.z, b.f0.z), 0.25 * length(separation));
    // Avoid washing out thin strokes for small fitting errors. Large misses
    // with poor color agreement can still use up to half the input mean.
    float error = min(residual.x, residual.y);
    float limit = 0.10 + 0.40 * saturate(0.5 * miss + 2 * error - 0.25);
    float fallback = limit * saturate(4 * error) * saturate(miss);
    rgb = lerp(rgb, raw, fallback);
#else
    // When both warps equal the raw midpoint, every blend gives that colour.
    [branch] if (passValue == 0 && (a.f1.y != 0 || any(a.rgb != raw))) {
        float3 s = float3(scores(a, b), 0);
        float3 alpha = exp(s - max(0, max(s.x, s.y)));
        alpha /= alpha.x + alpha.y + alpha.z;
        rgb = a.rgb * alpha.x + b.rgb * alpha.y + raw * alpha.z;
    }
#endif
#ifdef FX_PAIR_HUD
    float4 vA = hudTileAt(id, false), vB = hudTileAt(id, true);
    float3 colorA = 0, colorB = 0;
    float protectA = 0, protectB = 0;
    [branch] if (max(vA.z, vB.z) > 0.07) {
        protectA = hudProjected(id, vA.xy, vA.z, vA.w > 1.5, colorA);
        protectB = hudProjected(id, -vB.xy, vB.z, vB.w > 1.5, colorB);
    }
    float keep = max(protectA, protectB);
    float3 target = protectA >= protectB ? colorA : colorB;
    float moved = max(length(a.samplePos - id), length(b.samplePos - id));
    [branch] if (moved > 1 && difference(rgb, raw) > 0.025) {
        float fixedInk = keep < 0.8 ? hudFixedEdge(id) : 0;
        float a0 = length(a.samplePos - id) > 1 ? hudDonor(a.samplePos, false) : 0;
        float b0 = length(b.samplePos - id) > 1 ? hudDonor(b.samplePos, true) : 0;
        float a1 = 0, b1 = 0;
        if (max(a.repairMix.x, b.repairMix.y) > 0.03 && length(a.opposite - id) > 1) a1 = hudDonor(a.opposite, true);
        if (max(b.repairMix.x, a.repairMix.y) > 0.03 && length(b.opposite - id) > 1) b1 = hudDonor(b.opposite, false);
        // A repaired candidate is a mixture of three physical pixels.
        // Remove the contaminated contribution before normalizing the clean
        // remainder, rather than substituting another already-mixed warp.
        float wa = (1 - a.repairMix.x) * (1 - a.repairMix.y) * PHASE.y;
        float wb = (1 - b.repairMix.x) * (1 - b.repairMix.y) * PHASE.x;
        float wc = a.repairMix.x * PHASE.y + (1 - b.repairMix.x) * b.repairMix.y * PHASE.x;
        float wd = b.repairMix.x * PHASE.x + (1 - a.repairMix.x) * a.repairMix.y * PHASE.y;
        float strength = saturate(wa * a0 + wb * b0 + wc * a1 + wd * b1);
        [branch] if (strength > 0.015) {
            wa *= saturate(1 - 1.5 * a0);
            wb *= saturate(1 - 1.5 * b0);
            wc *= saturate(1 - 1.5 * a1);
            wd *= saturate(1 - 1.5 * b1);
            float sum = wa + wb + wc + wd;
            float3 repaired = raw;
            if (sum > 0.10) {
                repaired = (wa * colorAt(a.samplePos, false) + wb * colorAt(b.samplePos, true) +
                            wc * colorAt(a.opposite, true) + wd * colorAt(b.opposite, false)) /
                           sum;
            } else {
                float left = hudDonor(id, false), right = hudDonor(id, true);
                if (left < 0.15 && right > 0.4)
                    repaired = colorAt(id, false);
                else if (right < 0.15 && left > 0.4)
                    repaired = colorAt(id, true);
            }
            rgb = lerp(rgb, repaired, saturate(strength * 3.0));
        }
        rgb = lerp(rgb, raw, fixedInk);
    }
    rgb = lerp(rgb, target, keep);
#endif

#ifdef FX_HDR
    rgb = outputCode(rgb);
#endif
#if defined(FX_TIMED_PAIR) || defined(FX_PACK_RGB)
    return float4(rgb, 1);
#else
    outputImage[id] = float4(rgb, 1);
#endif
}

#ifdef FX_TIMED_PAIR
// Evaluate two phases together so the compiler can reuse both source pixels
// and the initial flow sample. Keep the dedicated midpoint path for even rates.
FX_STORE RWTexture2D<float4> mirroredImage : register(u4);
[numthreads(16,4,1)]
void composeAt(uint2 id : SV_DispatchThreadID) {
    if (any(id >= size)) return;
#ifdef FX_AUTO_CUT
    // Both requested times can be on the same side of a cut. Hold A at the tie.
    [branch] if (motion(id, false).x >= CUT_MOTION) {
#ifdef FX_CUSTOM_PHASES
        float3 a = imageA[id].rgb, b = imageB[id].rgb;
        outputImage[id] = float4(weights[30].y <= 0.5 ? a : b, 1);
        mirroredImage[id] = float4(weights[0].x <= 0.5 ? a : b, 1);
#else
        outputImage[id] = float4(imageA[id].rgb, 1);
        mirroredImage[id] = float4(imageB[id].rgb, 1);
#endif
        return;
    }
#endif
    PHASE = weights[30].yz;
    outputImage[id] = composeColor(id);
    // Supply the other phase as an independent constant, as in two
    // dispatches. Swizzling the first here changes rounding on the T600.
    PHASE = weights[0].xy;
    mirroredImage[id] = composeColor(id);
}
#endif

#ifdef FX_PACK_RGB
// Four RGB pixels occupy three RGBA8 texels. Keep the original UNORM
// conversion at the UAV store, including the rounding of every channel.
groupshared float3 firstRgb[64];
#ifdef FX_TIMED_PAIR
groupshared float3 lastRgb[64];
#endif

float4 packedChannels(float3 a, float3 b, uint lane) {
    if (lane == 0) return float4(a, b.r);
    if (lane == 1) return float4(a.gb, b.rg);
    return float4(a.b, b);
}

#ifdef FX_TIMED_PAIR
[numthreads(16,4,1)]
#else
[numthreads(8,8,1)]
#endif
void packRgb(uint2 id : SV_DispatchThreadID, uint index : SV_GroupIndex) {
    // Even padding lanes must reach the barrier. Clamp only the input
    // coordinate and discard any row padding during CPU readback.
    uint2 p = min(id, size - 1);
#ifdef FX_TIMED_PAIR
    PHASE = weights[30].yz;
#endif
    firstRgb[index] = composeColor(p).rgb;
#ifdef FX_TIMED_PAIR
    PHASE = weights[0].xy;
    lastRgb[index] = composeColor(p).rgb;
#endif
    GroupMemoryBarrierWithGroupSync();
    uint lane = id.x & 3;
    if (lane == 3 || any(id >= size)) return;
    uint2 dst = uint2(id.x - (id.x >> 2), id.y);
    outputImage[dst] = packedChannels(firstRgb[index], firstRgb[index + 1], lane);
#ifdef FX_TIMED_PAIR
    mirroredImage[dst] = packedChannels(lastRgb[index], lastRgb[index + 1], lane);
#endif
}
#endif

struct Record {
    float4 a0, a1, b0, b1;
    float3 left, right, raw;
};
RWStructuredBuffer<Record> records : register(u3);

[numthreads(64,1,1)]
void gather(uint index : SV_DispatchThreadID) {
    if (index >= passValue) return;
    uint pixel = indices[index];
#ifdef FX_PROBE_FLOW
    // Offline diagnostics only. Preserve the sample record stride and DLL interface.
    Record r = (Record)0;
    uint2 p = uint2(pixel % size.x, pixel / size.x);
    r.a0 = atGrid(p);
    r.a1 = vectors[p / 4];
#ifdef FX_PROBE_GATES
    r.b0 = alternatives[p / 4];
#endif
#else
    Candidate a, b;
    float3 raw;
    uint2 p = uint2(pixel % size.x, pixel / size.x);
    float2 residual = candidates(p, a, b, raw);
    Record r = {a.f0, a.f1, b.f0, b.f1, a.rgb, b.rgb, raw};
#ifdef FX_PROBE_BLEND
    // Test-only inputs for an independent CPU check of the flow-only blend.
    r.a1 = float4(residual, a.opposite - p);
    r.b1.zw = b.opposite - p;
#endif
#endif
    records[index] = r;
}

#ifdef FX_PIXEL_ART
// Optional post-pass for a single, rigid piece of artwork over a flat
// background. A group owns a disjoint 128x128 output tile. Only its search
// extends beyond the tile. Rejected tiles keep the normal flow output.
RWTexture2D<float4> secondFrame : register(u4);
RWTexture2D<float4> thirdFrame : register(u5);
RWTexture2D<float4> fourthFrame : register(u6);
RWTexture2D<float4> fifthFrame : register(u7);
groupshared int2 hintLo, hintHi, changeLo, changeHi;
groupshared int2 loA, hiA, loB, hiB;
groupshared uint invalid;

#define EXTEND_BOX(lo, hi, p) { InterlockedMin(lo.x, p.x); InterlockedMin(lo.y, p.y); \
                                InterlockedMax(hi.x, p.x); InterlockedMax(hi.y, p.y); }

float3 spritePixel(int2 p, int2 offset, int2 first, int2 last, float3 bg) {
    if (any(p < changeLo) || any(p > changeHi)) return imageA[p].rgb;
    int2 src = p - offset;
    if (any(src < first) || any(src > last)) return bg;
    return imageA[src].rgb;
}

void putSprite(uint i, uint2 dst, float4 color) {
    if (i == 1) outputImage[dst] = color;
    else if (i == 2) secondFrame[dst] = color;
    else if (i == 3) thirdFrame[dst] = color;
    else if (i == 4) fourthFrame[dst] = color;
    else fifthFrame[dst] = color;
}

[numthreads(16,16,1)]
void sprite(uint2 tile : SV_GroupID, uint2 local : SV_GroupThreadID, uint lane : SV_GroupIndex) {
#ifdef FX_AUTO_CUT
    if (vectors[uint2(0, 0)].x != 0) return;
#endif
    if (!lane) {
        hintLo = changeLo = loA = loB = int2(size);
        hintHi = changeHi = hiA = hiB = -1;
        invalid = 0;
    }
    GroupMemoryBarrierWithGroupSync();

    // coarsest is the downsampling factor of the selected luminance level.
    int2 origin = int2(tile) * 128;
    int2 minHint = int2(size), maxHint = -1;
    [unroll] for (int y = -128; y <= 128; y += 128) {
        [unroll] for (int x = -128; x <= 128; x += 128) {
            int2 p = origin + int2(local) * 8 + int2(x,y);
            if (all(p >= 0) && all(p < int2(size))) {
                float2 l = luma[p / int(coarsest)];
                if (l.x != l.y) {
                    minHint = min(minHint, p);
                    maxHint = max(maxHint, p);
                }
            }
        }
    }
    if (any(maxHint - minHint > 96)) InterlockedOr(invalid, 1);
    else if (maxHint.x >= 0) {
        EXTEND_BOX(hintLo, hintHi, minHint)
        EXTEND_BOX(hintLo, hintHi, maxHint)
    }
    GroupMemoryBarrierWithGroupSync();
    if (invalid || hintHi.x < 0 || any(hintHi - hintLo > 96)) return;

    // Find the exact changed rectangle, including antialiasing or small
    // details missed by the coarse pass. Reject clipped objects.
    int2 start = max(0, hintLo - 12);
    int2 stop = min(int2(size), hintHi + 20);
    for (int j = start.y + local.y; j < stop.y; j += 16) {
        for (int i = start.x + local.x; i < stop.x; i += 16) {
            int2 p = int2(i,j);
            if (any(imageA[p].rgb != imageB[p].rgb)) EXTEND_BOX(changeLo, changeHi, p)
        }
    }
    GroupMemoryBarrierWithGroupSync();
    int2 first = changeLo, last = changeHi;
    if (any(first > last) || any(first <= start) || any(last >= stop-1) ||
        any(last - first >= 96)) return;

    int2 center = (first + last) / 2;
    float3 top = imageA[int2(center.x, first.y-1)].rgb;
    float3 bottom = imageA[int2(center.x, last.y+1)].rgb;
    float3 left = imageA[int2(first.x-1, center.y)].rgb;
    float3 right = imageA[int2(last.x+1, center.y)].rgb;
    float3 bg = all(top == left) || all(top == right) ? top : bottom;
    if ((int)all(bg == top) + (int)all(bg == bottom) +
        (int)all(bg == left) + (int)all(bg == right) < 3) return;

    for (int y0 = first.y + local.y; y0 <= last.y; y0 += 16) {
        for (int x0 = first.x + local.x; x0 <= last.x; x0 += 16) {
            int2 p = int2(x0,y0);
            if (any(imageA[p].rgb != bg)) EXTEND_BOX(loA, hiA, p)
            if (any(imageB[p].rgb != bg)) EXTEND_BOX(loB, hiB, p)
        }
    }
    GroupMemoryBarrierWithGroupSync();
    int2 delta = loB - loA;
    if (any(loA > hiA) || any(loB > hiB) || all(delta == 0) ||
        any(hiB - hiA != delta) || any(hiA - loA < 1)) return;

    // Every texel must agree, including holes and multicolour interiors.
    for (int y1 = loA.y + local.y; y1 <= hiA.y; y1 += 16) {
        for (int x1 = loA.x + local.x; x1 <= hiA.x; x1 += 16) {
            int2 p = int2(x1,y1);
            if (any(imageA[p].rgb != imageB[p + delta].rgb)) InterlockedOr(invalid, 1);
        }
    }
    GroupMemoryBarrierWithGroupSync();
    if (invalid) return;

    bool packed = (passValue & 8) != 0;
    int n = int(passValue & 7);
    // Restore an unchanged one-grid-cell rim around the sprite. Round the
    // same region to four pixels for both RGB and RGBA output layouts.
    int2 begin = max(first - 4, origin);
    int2 end = min(last + 4, origin + 127);
    begin.x &= ~3;
    end.x |= 3;
    end = min(end, int2(size)-1);
    if (any(begin > end) || any(begin < start) || any(end >= stop)) return;
    for (int k = 1; k < n; ++k) {
        // Bits 4..8 suppress writes to omitted output slots.
        if (passValue & (1u << (k + 3))) continue;
        int2 shift = int2(round(float2((n-k)*loA + k*loB) / n)) - loA;
        for (int yy = begin.y + local.y; yy <= end.y; yy += 16) {
            for (int xx = begin.x + local.x * (packed ? 4 : 1); xx <= end.x; xx += packed ? 64 : 16) {
                int2 p = int2(xx,yy);
                if (packed) {
                    float3 c[4];
                    [unroll] for (int t=0;t<4;++t) {
                        int2 q = p + int2(t,0);
                        c[t] = spritePixel(min(q,int2(size)-1),shift,loA,hiA,bg);
                    }
                    uint2 dst = uint2((xx/4)*3,yy);
                    putSprite(k,dst,float4(c[0],c[1].r));
                    if (xx+1 < int(size.x)) putSprite(k,dst+uint2(1,0),float4(c[1].gb,c[2].rg));
                    if (xx+2 < int(size.x)) putSprite(k,dst+uint2(2,0),float4(c[2].b,c[3]));
                } else putSprite(k,p,float4(spritePixel(p,shift,loA,hiA,bg),1));
            }
        }
    }
}
#undef EXTEND_BOX
#endif
