// Generate both fine search levels in one pass. Keep a separate FP16
// average for the coarser levels so quantization cannot propagate up.
#ifdef FX_HALF_FLOW
cbuffer Shape : register(b0) { uint2 size; uint2 original; };
SamplerState linearClamp : register(s0);
#else
cbuffer Shape : register(b0) { uint2 size; };
#endif
Texture2D<float4> imageA : register(t0);
Texture2D<float4> imageB : register(t1);
#ifdef __spirv__
#define FX_STORE [[vk::image_format("unknown")]]
#else
#define FX_STORE
#endif
FX_STORE RWTexture2D<float2> fineLuma : register(u0);
FX_STORE RWTexture2D<float2> halfLuma : register(u1);
FX_STORE RWTexture2D<float2> halfSource : register(u2);

[numthreads(8, 8, 1)]
void luminance(uint2 id : SV_DispatchThreadID) {
    if (any(id * 2 >= size)) return;
    float2 sum = 0;
    const float3 coeff = float3(0.299, 0.587, 0.114);
    [unroll] for (uint j = 0; j < 4; ++j) {
        uint2 p = id * 2 + uint2(j & 1, j >> 1);
        uint2 at = min(p, size - 1);
#ifdef FX_HALF_FLOW
        // Sample the same 2x2 source blocks as the original half-flow pass.
        float2 uv = (2.0 * at + 1) / float2(original);
        float2 v = float2(dot(imageA.SampleLevel(linearClamp, uv, 0).rgb, coeff),
                          dot(imageB.SampleLevel(linearClamp, uv, 0).rgb, coeff));
#else
        float2 v = float2(dot(imageA[at].rgb, coeff), dot(imageB[at].rgb, coeff));
#endif
        if (all(p < size)) fineLuma[p] = v;
        // Match the original FP16 store/load before the first shrink.
        sum += f16tof32(f32tof16(v));
    }
    halfLuma[id] = sum * 0.25;
    halfSource[id] = sum * 0.25;
}
