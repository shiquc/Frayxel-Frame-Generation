    // The parent cell retains one actual velocity even when interpolation and
    // median filtering mix foreground and background. Compare in child units.
    bool useParent = false;
    if (!coarsest && max(size.x, size.y) <= 400) {
        float4 raw = vectors[uint2(p) / 8];
        float2 anchor = round(2 * (reverse ? raw.zw : raw.xy));
        bool slow = FX_GUARD && max(dot(anchor, anchor), dot(base, base)) <= 9;
        radius = slow ? 2 : 1;
        if (!slow && any(anchor != base)) {
            float primary = patchCost(p, base, reverse, spacing) + strength * length(base - prior);
            float backup = patchCost(p, anchor, reverse, spacing) + 0.035 * min(length(anchor - prior), 4);
            useParent = backup < primary;
            if (useParent) base = anchor;
        }
    }
