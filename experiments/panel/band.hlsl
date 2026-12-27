// Horizontal bands only. Each 32-row output has a 16-row halo on each side.
// A candidate border is a nearly uniform line across both frames, which must
// contrast with a nearby scanline. No coordinates or fixed colours are assumed.
Texture2D<uint> panelMask : register(t5);
RWTexture2D<uint> panelOut : register(u3);
groupshared float2 means[64];
groupshared uint topLine, bottomLine;
[numthreads(64,1,1)]
void classifyPanel(uint2 tile : SV_GroupID, uint lane : SV_GroupIndex) {
    if (!lane) {
        topLine = 64;
        bottomLine = 0;
    }
    int2 p = int2(tile*32)+int2(4,int(lane)-16);
    float2 x = luma[p], y = luma[p+int2(12,0)], z = luma[p+int2(23,0)];
    float2 low = min(x,min(y,z)), high = max(x,max(y,z));
    float2 avg = (x+y+z)/3;
    means[lane] = avg;
    GroupMemoryBarrierWithGroupSync();
    bool flat = max(high.x,high.y)-min(low.x,low.y)<0.064;
    float2 a = means[max(int(lane)-2,0)] - avg;
    float2 b = means[min(lane+2,63u)] - avg;
    bool edge = max(min(a.x,a.y),min(b.x,b.y))>0.104 ||
                min(max(a.x,a.y),max(b.x,b.y))< -0.104;
    if (flat && edge && p.y>=0 && p.y<int(size.y) && p.x+23<int(size.x)) {
        InterlockedMin(topLine,lane);
        InterlockedMax(bottomLine,lane);
    }
    GroupMemoryBarrierWithGroupSync();
    if (!lane) {
        uint first = max(16u,topLine), last = min(47u,bottomLine);
        uint active = (0xffffffffu << (first-16)) & (0xffffffffu >> (47-last));
        panelOut[tile] = bottomLine>=topLine+7 && last>=first ? active : 0;
    }
}
