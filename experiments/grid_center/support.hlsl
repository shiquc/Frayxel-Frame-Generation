// Reuse the original centre, with extra evidence before ranking candidates.
float weightedCost(float2 p, float2 q, float2 d, bool rev, float spacing) {
    float orig=patchCost(p,d,rev,spacing);
#ifdef BLEND
    [branch] if (all(p==q)) return orig;
    return lerp(orig,patchCost(q,d,rev,spacing),0.4);
#else
    float local=0;
    [unroll] for (int i=0;i<4;++i) {
#ifdef CROSS
        float2 offset=i<2?float2(1.5,0):float2(0,1.5);
        float2 t=p+((i&1)?offset:-offset);
#else
        float2 t=p+float2((i&1)?1.5:-1.5,(i&2)?1.5:-1.5);
#endif
        local+=abs(sourceLuma(t,rev)-sourceLuma(t+d,!rev));
    }
    return (orig+local)*(9.0/13.0);
#endif
}
