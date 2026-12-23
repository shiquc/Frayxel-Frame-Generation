// One thread covers a 2x2 input block. Clamp odd borders like the original shrink.
cbuffer Shape : register(b0) { uint2 size; };
Texture2D<float4> imageA : register(t0);
Texture2D<float4> imageB : register(t1);
RWTexture2D<float2> fineLuma : register(u0);
RWTexture2D<float2> halfLuma : register(u4);
RWTexture2D<float2> halfSource : register(u5);

[numthreads(8,8,1)]
void luminance(uint2 id: SV_DispatchThreadID) {
    if (any(id*2>=size)) return;
    float2 sum = 0;
    const float3 coeff = float3(0.299,0.587,0.114);
    [unroll] for (uint j=0;j<4;++j) {
        uint2 p = id*2 + uint2(j&1,j>>1);
        uint2 at = min(p,size-1);
        float2 v = float2(dot(imageA[at].rgb,coeff),dot(imageB[at].rgb,coeff));
        if (all(p<size)) fineLuma[p] = v;
        sum += f16tof32(f32tof16(v));
    }
    halfLuma[id] = sum * 0.25;
    halfSource[id] = sum * 0.25;
}
