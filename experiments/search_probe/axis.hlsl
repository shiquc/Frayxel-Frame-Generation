#ifdef FX_GUARDED_PAN
// Four anchors per group, four axes per anchor. One shared axis per 4x4 group.
groupshared float probeCosts[16];
groupshared uint probeAxis;
float2 probeOffset(uint axis, float along, float across) {
    if (axis == 0) return float2(along, across);
    if (axis == 1) return float2(across, along);
    return float2(along, (axis == 2 ? along : -along) + across);
}
float probeError(float2 p, float2 d) {
    float e = 0;
    [unroll] for (int i=0; i<5; ++i) {
        float2 q = p + (i==0 ? float2(0,0) : i==1 ? float2(2,0) : i==2 ? float2(-2,0)
                                                          : i==3 ? float2(0,2) : float2(0,-2));
        e += abs(luma.SampleLevel(linearClamp,q/size,0).x -
                 luma.SampleLevel(linearClamp,(q+d)/size,0).y);
    }
    return e;
}
void pickAxis(uint2 id, uint lane) {
    uint axis = lane % 4;
    float2 p = float2(id / 4) * 16 + 4 + 8 * float2((lane/4)%2,lane/8);
    float best = 0;
    if (all(p < size) && imageA[uint2(0,0)].x == 0) {
        best = probeError(p, 0);
        [loop] for (int step=5; step<=10; ++step) {
            float2 d = probeOffset(axis, step, 0);
            best = min(best, min(probeError(p,d),probeError(p,-d)));
        }
    }
    probeCosts[lane] = best;
    GroupMemoryBarrierWithGroupSync();
    if (!lane) {
        uint winner = 0;
        float minimum = 1e6;
        [unroll] for (uint k=0; k<4; ++k) {
            float s = probeCosts[k]+probeCosts[k+4]+probeCosts[k+8]+probeCosts[k+12];
            if (!k || s < minimum) {
                minimum = !k ? s*0.8 : s;
                winner = k;
            }
        }
        probeAxis = winner;
    }
    // The caller synchronizes the group before pairedCoarse reads probeAxis.
}
#endif
