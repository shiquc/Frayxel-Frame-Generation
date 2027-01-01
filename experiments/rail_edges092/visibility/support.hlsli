// If a fixed layer obscures one side of the strip, test whether the local
// motion continues towards the other side. Only change the estimated motion.
// The original chroma and visibility checks still apply downstream.
    bool stillLo = all(lo == 0);
    bool stillHi = all(hi == 0);
    [branch] if ((stillLo != stillHi) && any(abs(mid) > 3.f)) {
        float4 nearMotion = atGrid(anchor + (stillLo ? side : -side) * FX_NEAR);
        float4 diff = nearMotion - mid;
        float2 err = float2(dot(diff.xy,diff.xy),dot(diff.zw,diff.zw));
        float2 strengthSide = 1.f - smoothstep(1.f,9.f,err);
        float4 supported = .5f * (nearMotion + mid);
        v = lerp(v, supported, strengthSide.xxyy);
    }
