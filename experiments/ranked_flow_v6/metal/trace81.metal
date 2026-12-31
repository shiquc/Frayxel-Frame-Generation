#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
kernel void traceback81(texture2d<float,access::read> scores [[texture(0)]],
  texture2d<float,access::write> mapping [[texture(1)]],
  texture2d<float> path [[texture(2)]],
  uint lane [[thread_index_in_threadgroup]]){
    threadgroup float4 best[256];
    best[lane]=lane<160?scores.read(uint2(lane,0)):float4(0);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=128;d;d>>=1){
        if(lane<d&&best[lane+d].x>best[lane].x)best[lane]=best[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    float4 f=best[0];
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if(f.x<.245f){if(lane==0)mapping.write(float4(0),uint2(0));return;}
    float row=f.w>1.5f?3.5f:.5f;
    float factor=f.z*exp2((float(lane%16)-8.f)/896.f);
    float dx=f.y+(float(lane/16)-8.f)/6144.f;
    float3 c=0;
    for(int j=0;j<512;j++){
        float x=((float(j)+.5f)/512.f-.5f)*min(1.f,factor);
        float p=(x-dx)/factor;
        float3 l=path.sample(px,float2((.5f+p)*512.f,row)).rgb;
        float3 r=path.sample(px,float2((.5f+x)*512.f,row+1.f)).rgb;
        c+=float3(dot(l,l),dot(r,r),dot(l,r));
    }
    float ratio=path.read(uint2(0,row>2.f?5:2)).y;
    float loss=1.f-smoothstep(.20f,.34f,ratio);
    float score=c.z*rsqrt(max(c.x*c.y,.0001f))-.42f*abs(dx)-(.019f+.058f*loss+.16f*(1.f-smoothstep(.09f,.18f,ratio)))*abs(log2(factor));
    best[lane]=float4(score,dx,factor,f.w);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=128;d;d>>=1){
        if(lane<d&&best[lane+d].x>best[lane].x)best[lane]=best[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    f=best[0];
    if(!lane)mapping.write(float4(f.x-loss*.10f-.53f*(1.f-smoothstep(.12f,.22f,ratio)),f.x>=(loss>.01f?.245f:.48f)?f.w:0.f,f.z,f.y),uint2(0));
}
