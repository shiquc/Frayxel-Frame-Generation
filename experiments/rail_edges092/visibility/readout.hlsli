// Instrumentation injected inside composeColor, for 800 x 448, 6x SDR only.
// The first row of columns stores float scalars in little-endian RGBA bytes.
{
    uint k=id.x%48;
    float2 pp=float2(id.x<48?113:(id.x/48)-1,id.y);
    bool rev=k>=12;
    float gap=rev?PHASE.y:PHASE.x;
    float2 a0=motion(pp,!rev);
    float2 a1=pp+gap*a0;
    float2 a2=motion(a1,rev);
    float2 a3=pp-gap*a2;
    float2 a4=lerp(a1,a3,.55);
    float2 a5=pp-gap*motion(a4,rev);
    float2 pair=k%12<2?a0:k%12<4?a1:k%12<6?a2:k%12<8?a3:k%12<10?a4:a5;
    float val=pair[k%2];
    uint2 loc=uint2(pp);
    Candidate a=warp(pp,false), b=warp(pp,true);
    Candidate u,v;
    float3 raw;
    float2 cost=candidates(loc,u,v,raw);
    if(k>=24) val=atGrid(float2(40,id.y))[(k-24)%4];
    if(k>=28) val=float4(a.opposite,b.opposite)[k%4];
    if(k>=32) val=float4(a.rgb.r,b.rgb.r,a.f0.z,b.f0.z)[k%4];
    if(k>=36) val=float4(a.f1.w,b.f1.w,cost)[k%4];
    if(k>=40) val=float4(u.rgb.r,v.rgb.r,raw.r,u.f1.z)[k%4];
    if(k>=44) val=float4(float(outside(a.opposite)),float(outside(b.opposite)),PHASE)[k%4];
    uint bits=asuint(val);
    return float4(bits&255,(bits>>8)&255,(bits>>16)&255,bits>>24)/255.f;
}
