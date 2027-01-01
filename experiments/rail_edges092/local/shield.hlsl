// Reuse the first experiment's profile rejection and off-screen correction.
#define correctLines firstExperiment
#include "../candidate.hlsl"
#undef correctLines

// Leave high-contrast edges alone on either side of the warp. The two
// directions do not necessarily see the same surface at this grid point.
float movementWeight(float2 p,float2 v,bool reverse) {
    float2 q=p+v;
    float2 uv=q/(4.f*float2((imageSize+3)/4));
    float4 back=vectors.SampleLevel(bilinear,uv,0);
    float2 cycle=v+(reverse?back.xy:back.zw);
    float speed=length(v);
    float agree=1.f-smoothstep(.6f,3.f,length(cycle));
    float trust=lerp(1.f,agree,smoothstep(2.f,9.f,speed));
    float a=channel(readLuma(p),reverse).x;
    float b=channel(readLuma(q),reverse).y;
    float energy=0;
    [unroll] for(int i=0;i<4;i++) {
        float2 offset=float2((i&1)?2.f:-2.f,(i&2)?2.f:-2.f);
        float2 x=float2(channel(readLuma(p+offset),reverse).x-a,
                        channel(readLuma(q+offset),reverse).y-b);
        energy+=dot(x,x);
    }
    float quiet=1.f-smoothstep(.023f,.16f,energy);
    return smoothstep(.3f,.9f,speed)*trust*quiet;
}
[numthreads(8,8,1)]
void correctLines(uint2 gid:SV_DispatchThreadID) {
    if(any(gid>=(imageSize+3)/4)) return;
    float4 c=vectors[gid];
    float2 p=min(float2(gid)*4+2.f,float2(imageSize)-.5f);
    float4 sx=lines[uint2(0,0)],sy=lines[uint2(1,0)];
    float gate=max(sx.y,sy.y)>0.f ? 0.f : 1.f-max(sx.w,sy.w);
    if(max(sx.y,sy.y)<=.006f) {
        uint2 band=uint2(p*float2(tilesX,tilesY)/float2(imageSize))+1;
        sx=lines[uint2(0,band.y)];
        sy=lines[uint2(1,band.x)];
    }
    [branch] if(c.x<16384.f && max(sx.y,sy.y)>.006f) {
        c.xy=lineCorrection(p,c.xy,sx,sy,false);
        c.zw=lineCorrection(p,c.zw,sx,sy,true);
    } else if(c.x<16384.f && gate>0.f) {
        float4 smoothV=localFlow(gid,c);
        float2 w=float2(movementWeight(p,c.xy,false),movementWeight(p,c.zw,true));
        c=lerp(c,c+(smoothV-c)*w.xxyy,gate);
    }
    dst[gid]=c;
}
