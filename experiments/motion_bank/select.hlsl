#ifdef FX_STANDARD_FLOW
Texture2D<float4> bankIn : register(t5);

void testPath(float2 p, float2 d, inout float lowest, inout float3 selected) {
    float2 u = p - PHASE.x*d, v = p + PHASE.y*d;
    if (outside(u) || outside(v)) return;
    float3 x = colorAt(u, false), y = colorAt(v, true);
    float same = difference(x,y);
    // Verify the track against the primary flow at both source locations.
    float du = length(motion(u,false)-d), dv = length(motion(v,true)+d);
    float penalty = min(0.12, (min(du,dv) + 0.25*max(du,dv)) * 0.012);
    float score = same + penalty;
    if (score < lowest) {
        lowest = score;
        selected = x*PHASE.y + y*PHASE.x;
    }
}

float3 resolveBank(uint2 p, float3 original, float2 residual, float miss, float mismatch) {
    // The same composition logic sees either 2 or 4 discrete paths.
    float doubt = 0.5*(residual.x + residual.y) + 0.35*mismatch;
    [branch] if (max(size.x,size.y) <= 400 || doubt < 0.045 || miss < 0.6) return original;
    float best = 2;
    float3 selected = original;
    float4 v = vectors[p/4];
    testPath(p, v.xy, best, selected);
    testPath(p, -v.zw, best, selected);
#ifdef BANK_EXTRA
    float4 w = bankIn[p/4];
    if (any(v.xy != w.xy)) testPath(p, w.xy, best, selected);
    if (any(v.zw != w.zw)) testPath(p, -w.zw, best, selected);
#endif
#ifdef BANK_BOLD
    float trust = saturate(10*(doubt-best-0.01)) * saturate(1-3*best);
#else
    float trust = 0.65 * saturate(8*(doubt-best-0.04)) * saturate(1-6*best);
#endif
    return lerp(original, selected, trust);
}
#endif
