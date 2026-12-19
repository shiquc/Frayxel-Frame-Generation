#if defined(FX_AUTO_CUT) && (defined(FX_FINE_GRID) || defined(FX_SPARSE_GRID))
    // Only the final 3x search has a camera fit. Work in this level's pixels.
    float2 r = (p + 0.5 - size * 0.5) / size.x;
    [branch] if (passValue && abs(r.x) > 0.20) {
        float2 model = imageB[uint2(0,0)].xy;
#ifdef FX_SPARSE_GRID
        model *= 0.5;
#endif
#ifdef FX_HALF_REFINE
        float localCost = score;
#else
        float localCost = cost;
#endif
        [branch] if (model.x * model.y > 0.0049 * size.x * size.x && localCost > 0.16) {
            // Rectilinear horizontal rotation. Reverse both components for
            // the other endpoint. c*k/w^2 is tan(angle)^2.
            float2 m = (reverse ? -model : model) / size.x;
            float z = 1.0 - m.y * r.x;
            float2 q = float2(r.x + m.x, r.y * sqrt(1.0 + m.x * m.y)) / z;
            float2 d = (q - r) * size.x;
            float2 e = d - best;
            [branch] if (z > 0.5 && dot(e,e) > 2.25 &&
                         all(p+d >= 2) && all(p+d < float2(size)-2)) {
                float trial = patchCost(p, d, reverse, spacing);
                if (trial + 0.035 < localCost * 0.9) best = d;
            }
        }
    }
#endif
