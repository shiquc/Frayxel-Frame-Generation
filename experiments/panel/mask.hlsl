// Each group reads two perpendicular sets of scanlines in a 32 px tile.
// Record positions of the stable runs in the two endpoint images.
Texture2D<uint> panelMask : register(t5);
RWTexture2D<uint> panelOut : register(u3);
groupshared uint spans[2];
[numthreads(64,1,1)]
void classifyPanel(uint2 tile : SV_GroupID, uint lane : SV_GroupIndex) {
    if (lane < 2) spans[lane] = 0;
    GroupMemoryBarrierWithGroupSync();
    bool vertical = lane >= 32;
    uint k = lane & 31;
    uint2 start = 32 * tile + (vertical ? uint2(k,0) : uint2(0,k));
    uint2 axis = vertical ? uint2(0,1) : uint2(1,0);
    uint2 across = axis.yx;
    uint hits = 0;
    [unroll] for (uint i=0; i<8; ++i) {
        uint2 q = start + (4*i+1)*axis;
        float2 center = luma[q];
        float2 neighbor = luma[q + 2*across];
        float2 delta = center-neighbor;
        bool edge = min(delta.x,delta.y) > 0.10 || max(delta.x,delta.y) < -0.10;
        if (all(q+2*across<size) && edge &&
            min(abs(center.x-center.y),abs(neighbor.x-neighbor.y)) < 0.045)
            hits |= 1u<<i;
    }
    if (hits & (hits>>1) & (hits>>2))
        InterlockedOr(spans[vertical ? 1 : 0],1u<<k);
    GroupMemoryBarrierWithGroupSync();
    if (!lane) {
        uint rows = spans[0], cols = spans[1];
        panelOut[tile] = countbits(rows)>=2 && countbits(cols)>=2 ? 1u : 0u;
    }
}
