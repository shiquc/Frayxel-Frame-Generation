    // Leave successful repairs intact. The endpoint delta bounds the distance
    // from the temporal mean to either stationary endpoint for fixed phases.
    float excess = rgb.g - raw.g - max(PHASE.x, PHASE.y) * a.f1.z;
    [branch] if (excess > 0.055) {
        bool first = a.rgb.g > b.rgb.g;
        float2 q = first ? a.origin : b.origin;
        float3 clean = first ? b.rgb : a.rgb;
        float2 dist = abs(q - id);
        [branch] if (max(dist.x, dist.y) > 1 && !outside(q) && clean.g < rgb.g - 0.035) {
            float3 src = colorAt(q, !first);
            float3 match = colorAt(q, first);
            float low = min(src.r, min(src.g, src.b));
            float chroma = max(src.r, max(src.g, src.b)) - low;
            float ink = saturate((low - 0.50) * 6) * saturate(1 - chroma * 8);
            float stable = saturate(1 - difference(src, match) * 25);
            float reduce = saturate((excess - 0.055) * 10) * ink * stable;
            // Do not pull the result below the original temporal mean.
            float bound = saturate((rgb.g - raw.g) / max(rgb.g - clean.g, 0.035));
            rgb = lerp(rgb, clean, reduce * bound);
        }
    }
