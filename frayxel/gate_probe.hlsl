// Appended to midpoint.hlsl by post_gates. The diagnostic DLL supplies t5/u4.
// Evaluate every test independently, including those the runtime would skip.
float4 inspectMotion(uint2 id, float2 p, float2 prior, bool reverse, out uint flags) {
    flags = 0;
    float2 runner;
    float cost;
    float2 best = search(p, prior, reverse, runner, cost);
    uint edge = max(size.x, size.y);
    if (coarsest || edge <= 100 || cost < 0) return float4(best, best);
    if (edge <= 200) return float4(best, runner);
    float4 parent = 2 * alternatives[id / 2];
    float2 anchor = reverse ? parent.zw : parent.xy;
    if (dot(anchor - best, anchor - best) < 9) return float4(best, best);

    float2 alt = anchor;
    float minimum = 1e6;
    [loop] for (int y = -1; y <= 1; ++y) {
        [loop] for (int x = -1; x <= 1; ++x) {
            float2 d = anchor + float2(x, y);
            float error = patchCost(p, d, reverse, 1.85);
            if (error < minimum) {
                minimum = error;
                alt = d;
            }
        }
    }
    uint w, h;
    vectors.GetDimensions(w, h);
    int2 cell = int2(floor((p + alt + 0.5) / 8 - 0.5));
    float cycle = 1e6;
    [unroll] for (int k = 0; k < 4; ++k) {
        int2 at = clamp(cell + int2(k & 1, k >> 1), int2(0, 0), int2(w, h) - 1);
        float4 a = 2 * vectors[at], b = 2 * alternatives[at];
        cycle = min(cycle, min(length(alt + (reverse ? a.xy : a.zw)),
                               length(alt + (reverse ? b.xy : b.zw))));
    }
    flags = 1;
    if (minimum < cost) flags |= 2;
    if (length(alt) > length(best) + 2) flags |= 4;
    if (length(alt) < 48) flags |= 8;
    if (cycle < 1.25 + 0.12 * length(alt)) flags |= 16;
    if (minimum + 0.10 < patchCost(p, best, reverse, 1.85)) flags |= 32;
    return float4(best, alt);
}

void gateEstimate(uint2 id, float2 p, float4 prior) {
    uint edge = max(size.x, size.y);
    if (edge > FX_PROBE_GATES) {
        // Carry the exact cell record to the full-resolution gather pass.
        nextVectors[id] = vectors[id / 2];
        nextAlternatives[id] = alternatives[id / 2];
        return;
    }
    uint ab, ba;
    float4 a = inspectMotion(id, p, prior.xy, false, ab);
    if (edge > FX_PROBE_GATES / 2) {
        nextVectors[id] = a;
        // The sentinel makes a missing diagnostic texture detectable.
        nextAlternatives[id] = float4(ab, edge, 0, 731);
        return;
    }
    float4 b = inspectMotion(id, p, prior.zw, true, ba);
    // Earlier levels must make their normal decisions before we inspect this one.
    if (ab == 63) a = a.zwxy;
    if (ba == 63) b = b.zwxy;
    nextVectors[id] = float4(a.xy, b.xy);
    nextAlternatives[id] = float4(a.zw, b.zw);
}
