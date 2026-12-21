#if defined(FX_FINE_GRID) && !defined(FX_PERFORMANCE)
// t0 holds the cut marker during flow estimation. t1 still holds frame B.
Texture2D<float4> probeA : register(t5);
float2 probeChroma(float2 spot, bool second) {
    float2 uv = spot / size;
    float3 v = second ? imageB.SampleLevel(linearClamp, uv, 0).rgb
                      : probeA.SampleLevel(linearClamp, uv, 0).rgb;
    return v.rb - v.gg;
}
#endif
