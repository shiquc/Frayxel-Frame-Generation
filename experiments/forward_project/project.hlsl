// One 32-bit winner per 4x4 destination block, per requested phase.
#ifdef BUILD_PROJECT
#undef luminance
RWTexture2D<uint> landing : register(u3);

void sendMotion(float2 p, float2 d, bool reverse, uint2 extent) {
    float speed = length(d);
    if (speed < 6 || speed > 1000 || outside(p+d)) return;
    float closure = length(d + motion(p+d, !reverse));
    if (closure > min(4, 1.5 + speed * 0.04)) return;
    int2 v = int2(round(reverse ? -d : d));
    uint packed = (uint(v.x+1024)<<11) | uint(v.y+1024);
    [loop] for (uint i=1; i<passValue; ++i) {
        float t = (reverse ? passValue-i : i) / float(passValue);
        float2 target = p + t*d;
        uint2 cell = uint2((target + 0.5)*0.25);
        float4 local = vectors[cell];
        float2 fa = local.xy - v, fb = local.zw + v;
        if (max(dot(fa,fa),dot(fb,fb)) < 9) continue;
        float dist = length(target - (4.0*cell + 1.5));
        uint score = uint(clamp(512 + min(speed,160)*2 - closure*48 - dist*36,1,1023));
        cell.y += (i-1)*extent.y;
        InterlockedMax(landing[cell], (score<<22)|packed);
    }
}

[numthreads(8,8,1)]
void luminance(uint2 id : SV_DispatchThreadID) {
    uint2 extent=(size+3)/4;
    if (any(id>=extent)) return;
    float4 local=vectors[id];
    float2 p=min(id*4.0+1.5,float2(size)-1);
    sendMotion(p,local.xy,false,extent);
    sendMotion(p,local.zw,true,extent);
}
#else
Texture2D<uint> landing : register(t6);
float3 projected(uint2 id, float3 rgb, float3 raw, Candidate a, Candidate b, float error, float miss) {
    uint2 cell = id/4;
    cell.y += (uint(PHASE.x*passValue)-1)*((size.y+3)/4);
    uint key = landing[cell];
    [branch] if (key==0 || a.f1.z < 0.035 || (all(a.rgb==raw) && all(b.rgb==raw))) return rgb;
    float2 v=float2((key>>11)&2047,key&2047)-1024;
    float2 src=id-PHASE.x*v, dst=id+PHASE.y*v;
    float2 da=dst-a.opposite, db=src-b.opposite;
    float separation=min(length(da)/PHASE.y,length(db)/PHASE.x);
    if (separation<3 || outside(src) || outside(dst)) return rgb;
    float3 left=colorAt(src,false), right=colorAt(dst,true);
    float cost=difference(left,right);
    float faster=length(v)-max(length(a.opposite-id)/PHASE.y,length(b.opposite-id)/PHASE.x);
    float front=saturate((faster-3)/5)*saturate(1.2-12*cost);
    float match=saturate((error-cost-0.015)*12)*saturate(1.2-7*cost)*saturate(miss);
#if defined(FRONT)
    float weight=front;
#elif defined(MATCH)
    float weight=match;
#else
    float weight=max(0.65*front,match);
#endif
    weight*=saturate(0.5*(separation-3))*saturate((a.f1.z-0.035)*16);
    return lerp(rgb,left*PHASE.y+right*PHASE.x,weight);
}
#endif
