// A 4x4 coarse group contributes at most 32 votes. Pack plus and minus
// in separate bytes. Count reverse vectors in the forward convention.
groupshared uint directionVotes;

uint wideVote(float x) {
    return x >= 5 ? 1u : (x <= -5 ? 256u : 0u);
}

float4 supportedMotion(uint2 id, uint lane) {
    if (lane == 0) directionVotes = 0;
    GroupMemoryBarrierWithGroupSync();
    bool valid = all(id < (size + 3) / 4);
    bool cut = imageA[uint2(0, 0)].x != 0;
    float4 local = 0, trial = 0;
    uint a = 0, b = 0;
    if (valid && !cut) {
        float2 p = min(id * 4.0 + 1.5, float2(size) - 1);
        trial = pairedCoarse(p, local);
        a = wideVote(trial.x);
        b = wideVote(-trial.z);
        if (a + b != 0) InterlockedAdd(directionVotes, a + b);
    }
    // Even inactive lanes at partial edges must reach both barriers.
    GroupMemoryBarrierWithGroupSync();
    uint plus = directionVotes & 255u, minus = directionVotes >> 8;
    uint winner = plus >= minus ? 1u : 256u;
    if (max(plus, minus) < MIN_SUPPORT) winner = 0;
    if (a != winner) trial.xy = local.xy;
    if (b != winner) trial.zw = local.zw;
    return cut ? CUT_MOTION.xxxx : trial;
}
