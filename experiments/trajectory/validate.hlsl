#if defined(FX_FLOW_ONLY) && !defined(FX_HDR)
    // A velocity discontinuity can derail the inverse warp. Test the
    // longer displacement as one hypothesis, never as a foreground label.
    // Equal colors include protected HUD strokes.
    float risk = max(a.f1.y, 0.5 * (residual.x + residual.y));
    [branch] if (risk > 0.06 && any(a.rgb != b.rgb)) {
        float2 va = motion(id, false);
        float2 vb = -motion(id, true);
        float2 d = dot(va, va) > dot(vb, vb) ? va : vb;
        float2 pa = id - PHASE.x * d;
        float2 pb = id + PHASE.y * d;
        [branch] if (dot(va-vb, va-vb) > 64 && !outside(pa) && !outside(pb)) {
            // Require both endpoints to send the point back to the output pixel.
            float ea = PHASE.x * length(motion(pa, false) - d);
            float eb = PHASE.y * length(motion(pb, true) + d);
            float support = saturate(1 - 0.5 * max(ea, eb));
            float3 ca = colorAt(pa, false), cb = colorAt(pb, true);
            float gain = saturate(10 * (risk - difference(ca, cb) - 0.035));
            rgb = lerp(rgb, ca * PHASE.y + cb * PHASE.x,
                       gain * support * 2 * min(PHASE.x, PHASE.y));
        }
    }
#endif
