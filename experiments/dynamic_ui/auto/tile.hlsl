#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR) && !defined(FX_PACK_RGB)
#define FX_UI_TEST
groupshared uint uiCounts;

bool darkPanel(float3 c) {
    float top = max(c.x, max(c.y,c.z));
    return top < 0.28 && top - min(c.x,min(c.y,c.z)) < 0.065;
}

// One vote per thread. Both 8x8 and 16x4 workgroups fit in a 16x16 tile.
// Four independent 7-bit counts cannot carry into each other (64 lanes).
bool uiTile(uint2 id, uint lane) {
    if (!lane) uiCounts = 0;
    GroupMemoryBarrierWithGroupSync();
    uint2 p = (id & ~15u) + uint2(lane%8,lane/8)*2 + 1;
    float3 x = imageA[min(p,size-1)].rgb;
    float3 y = imageB[min(p,size-1)].rgb;
    bool a = darkPanel(x), b = darkPanel(y);
    bool ink = all(x > 0.78) || all(y > 0.78);
    bool change = any(abs(x-y) > 0.12);
    uint vote = (a ? 1u : 0u) + (b ? 128u : 0u) +
                (ink ? 16384u : 0u) + (change ? 2097152u : 0u);
    InterlockedAdd(uiCounts,vote);
    GroupMemoryBarrierWithGroupSync();
    uint left = uiCounts & 127u;
    uint right = (uiCounts >> 7) & 127u;
    uint white = (uiCounts >> 14) & 127u;
    uint changed = uiCounts >> 21;
    bool textChange = min(left,right) >= 26 && white >= 1 && changed >= 2;
    bool panelSwitch = max(left,right) >= 58 && min(left,right) >= 8 &&
                       min(left,right) <= 48 && changed >= 10;
    return textChange || panelSwitch;
}
#endif
