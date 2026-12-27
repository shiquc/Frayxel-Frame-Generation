    // Reuse the endpoint mismatch and check only conspicuous displacements.
    float delta = a.f1.z;
    float err = difference(rgb, raw);
#ifdef SOFT_GATE
    [branch] if (delta < 0.090 && err > 0.030 + 0.4*delta) {
#else
    [branch] if (delta < 0.072 && err > 0.045 + delta) {
#endif
        float4 v = atGrid(id);
        // Either matching projection can explain a stationary-looking world edge.
        float fa = difference(colorAt(id+v.xy, true),raw);
        float fb = difference(colorAt(id+v.zw, false),raw);
#ifdef SOFT_GATE
        float trust = saturate((min(fa,fb) - 0.018 - 0.35*delta)*32);
#else
        float trust = saturate((min(fa,fb) - 0.030 - delta)*20);
#endif
        [branch] if (trust > 0)
            rgb = lerp(rgb, raw, trust * hudEdge(float2(id)));
    }
