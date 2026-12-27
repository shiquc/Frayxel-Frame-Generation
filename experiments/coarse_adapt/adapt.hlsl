// The original, voted motion is always the fallback. Displacements here
// are in coarse pixels. Each valid thread can offer one proposal per direction.
groupshared float4 offers[16];

bool admissible(float2 p, float2 d) {
    float2 q = p + d;
    return all(q >= 1) && all(q < float2(size) - 1);
}

float2 improve(float2 p, float2 seed, bool rev, float spacing, float original) {
    if (original < START_COST || all(seed == 0)) return 0;
    float winner = original * RATIO - 0.04;
    float2 v = 0;
    [loop] for (int i=0; i<9; ++i) {
        float2 d = seed + float2(i%3-1,i/3-1);
        if (!admissible(p,d) || all(abs(d)<=4) || (abs(d.x)<=10 && abs(d.y)<=1)) continue;
        float cost = patchCost(p,d,rev,spacing) + 0.003*length(d);
        if (cost < winner) { winner=cost; v=d; }
    }
    return v;
}

float4 propose(float2 p, float4 current) {
    float spacing = max(size.x,size.y)>100 ? 1.85 : 1.5;
    float2 old = float2(patchCost(p,current.xy,false,spacing),
                        patchCost(p,current.zw,true,spacing));
    [branch] if (max(old.x,old.y)<START_COST) return 0;
    float4 seed = 0;
    float2 best = 100;
    [loop] for (int y=-8; y<=8; y+=STRIDE) {
        [loop] for (int x=-16; x<=16; x+=STRIDE) {
            float2 d = float2(x,y);
            if ((abs(x)<=4 && abs(y)<=4) || (abs(x)<=10 && abs(y)<=1) || !admissible(p,d)) continue;
#ifdef LIGHT
            float2 score = 0;
            [unroll] for (int j=0; j<9; ++j) {
                float2 pt = p + 3*float2(j%3-1,j/3-1) + 0.5;
                score += abs(luma.SampleLevel(linearClamp,pt/size,0) -
                             luma.SampleLevel(linearClamp,(pt+d)/size,0).yx);
            }
            score *= 25.0/9.0;
#else
            float2 score = patchCosts(p,d,spacing);
#endif
            score += 0.003*length(d);
            if (score.x < best.x) seed.xy=d;
            if (score.y < best.y) seed.zw=d;
            best=min(best,score);
        }
    }
    return float4(improve(p,seed.xy,false,spacing,old.x),
                  improve(p,seed.zw,true,spacing,old.y));
}

float4 acceptOffers(float4 current, float4 value) {
    uint2 votes=0;
    [loop] for (int i=0; i<16; i++) {
        float4 v=offers[i];
        // Compare both directions after converting to A-to-B convention.
        votes.x += uint(all(abs(v.xy-value.xy)<=2)) + uint(all(abs(v.zw+value.xy)<=2));
        votes.y += uint(all(abs(v.xy+value.zw)<=2)) + uint(all(abs(v.zw-value.zw)<=2));
    }
    if (any(value.xy!=0) && votes.x>=SUPPORT) current.xy=value.xy;
    if (any(value.zw!=0) && votes.y>=SUPPORT) current.zw=value.zw;
    return current;
}
