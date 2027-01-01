cbuffer Params : register(b0) { uint2 imageSize; uint2 unused; }
Texture2D<float4> vectors : register(t3);
RWTexture2D<float4> dst : register(u0);
[numthreads(8,8,1)]
void correctLines(uint2 gid : SV_DispatchThreadID) {
 if(all(gid < (imageSize+3)/4)) dst[gid]=vectors[gid];
}
