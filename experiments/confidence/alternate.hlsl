#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)
    // Probe a slower trajectory at a fast/slow boundary. Never touch protected HUD.
    float risk = max(a.f1.y, 0.5 * (residual.x + residual.y));
    [branch] if (risk > 0.06 && any(a.rgb != b.rgb)) {
        float4 localMotion = atGrid(id);
        float2 va = localMotion.xy, vb = -localMotion.zw;
        float2 d = dot(va, va) < dot(vb, vb) ? va : vb;
        float2 pa = float2(id) - PHASE.x * d;
        float2 pb = float2(id) + PHASE.y * d;
        float gap = length(va - vb);
        [branch] if (gap > 8 && !outside(pa) && !outside(pb)) {
            float3 ca = colorAt(pa, false), cb = colorAt(pb, true);
            float agreement = saturate(10 * (risk - difference(ca, cb) - 0.035));
            float support = saturate((gap - 8) / (12 + length(d)));
            rgb = lerp(rgb, ca * PHASE.y + cb * PHASE.x,
                       agreement * support * min(PHASE.x, PHASE.y));
        }
    }
#endif
