// Test-only replay of an entire previously observed or edited motion grid.
Texture2D<float4> replay : register(t6);
RWTexture2D<float4> target : register(u0);
[numthreads(8,8,1)]
void main(uint2 id : SV_DispatchThreadID) {
    uint w,h;
    replay.GetDimensions(w,h);
    if (all(id<uint2(w,h))) target[id]=replay[id];
}
