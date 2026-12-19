// Injected only into performance half-flow compositors in the experiment DLL.
#ifdef FX_SIDE_ML
// WEIGHTS
float4 sideInfo(Candidate c, bool reverse) {
#ifdef FX_SIDE_TINY
    return float4(c.matchError * (255.0 / 64), 0, min(c.unclampedMiss / 8, 5), 0);
#else
    float cycle = length(c.velocity + motion(c.opposite, !reverse));
    return min(float4(c.matchError * (255.0 / 64), cycle / 8,
                      c.unclampedMiss / 8, length(c.velocity) / 32), 5);
#endif
}
#endif

float3 chooseSide(Candidate a, Candidate b, float3 base, float2 phase) {
    float separation = difference(a.unrepaired, b.unrepaired);
    float2 change = float2(difference(base, a.unrepaired), difference(base, b.unrepaired));
    bool2 eligible = bool2(a.f1.w == 0, b.f1.w == 0) && change >= 8.0 / 255;
    [branch] if (separation < 20.0 / 255 || !any(eligible)) return base;
#ifdef FX_SIDE_ML
    float4 la = sideInfo(a, false);
    float4 lb = sideInfo(b, true);
    float2 fa = float2(outside(a.opposite), a.f1.w);
    float2 fb = float2(outside(b.opposite), b.f1.w);
    float3 factors = float3(separation, change) * (255.0 / 64);
    bool left = eligible.x && sideScore(la, fa, lb, fb, factors.x, factors.y, phase.x) > 0;
    bool right = eligible.y && sideScore(lb, fb, la, fa, factors.x, factors.z, phase.y) > 0;
#else
    // Existing opposite-color samples and trajectory misses only.
    float2 cost = float2(a.matchError, b.matchError) +
                  0.035 * float2(a.f0.z, b.f0.z);
    bool left = eligible.x && cost.x < 0.10 && cost.x + 0.08 < cost.y;
    bool right = eligible.y && cost.y < 0.10 && cost.y + 0.08 < cost.x;
#endif
    if (left == right) return base;
    return lerp(base, left ? a.unrepaired : b.unrepaired, 0.5);
}
