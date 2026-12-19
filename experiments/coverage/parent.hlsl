#if !defined(FX_FLOW_COARSE) && !defined(FX_SPARSE_GRID)
    // Recheck the parent without filtering across motion boundaries.
    if (!coarsest && longEdge > 100 && longEdge <= 400 && cost > 0.5) {
        float4 raw = vectors[uint2(p) / 8];
        float2 d = 2 * (reverse ? raw.zw : raw.xy);
        if (dot(d-prior, d-prior) >= 4) {
            float trial = patchCost(p, d, reverse, spacing) + 0.02 * min(length(d-prior), 4);
            if (trial < cost) { best = d; cost = trial; }
        }
    }
#endif
