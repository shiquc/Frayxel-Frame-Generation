// Keep the nearest raw parent available even if the smoothed prior moved away.
float2 protect(float2 p, bool reverse, float2 best, float cost, float spacing) {
    float2 cell = floor((p+0.5)/8);
    float4 pair = atGrid(4*cell+1.5);
    float2 parent = 2*(reverse ? pair.zw : pair.xy);
    float speed = length(parent);
    [branch] if (speed < 9 || length(parent-best)<3 || length(best)>0.87*speed)
        return best;
    float2 end = p+parent;
    if (any(end<0) || any(end>=size)) return best;
#if defined(LOCK)
    return parent;
#else
    // Check the return motion on the projected coarse cell, not at the source.
    float4 v = atGrid(4*floor((end+0.5)/8)+1.5);
    float2 back = 2*(reverse ? v.xy : v.zw);
    bool agrees = length(parent+back) < 1.25+0.075*speed;
#ifdef CHECK
    if (!agrees) return best;
    return patchCost(p,parent,reverse,spacing)<cost+0.25 ? parent : best;
#else
#ifdef STRICT
    if (!agrees) return best;
#endif
#if defined(FAST) || defined(SAFE)
    if (speed < 0.075 * max(size.x,size.y)) return best;
#endif
#if defined(MARGIN) || defined(SAFE)
    float limit = cost * 0.88 - (agrees ? 0.02 : 0.20);
#else
    float limit = cost + (agrees ? 0.10 : -0.14);
#endif
    float2 axis = abs(parent.x)>abs(parent.y) ? float2(1,0) : float2(0,1);
    [loop] for (int i=-2;i<=2;++i) {
        float2 d = parent+axis*i;
        float trial = patchCost(p,d,reverse,spacing)+0.035*abs(i);
        if (trial<limit) {
            best=d;
            limit=trial;
        }
    }
    return best;
#endif
#endif
}
