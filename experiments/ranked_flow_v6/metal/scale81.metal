// Simultaneous scale and translation search over either axis. Evaluate
// cosine similarity on the shorter profile to accommodate entering content.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
kernel void scale81(texture2d<float> path [[texture(0)]],texture2d<float,access::write> scores [[texture(1)]],
 uint lane [[thread_index_in_threadgroup]],uint group [[threadgroup_position_in_grid]]){
    bool a=path.read(uint2(0,2)).x>.5f,b=path.read(uint2(0,5)).x>.5f;
    if(a==b){if(lane==0)scores.write(float4(0),uint2(group,0));return;}
    float row=b?3.5f:.5f;
    float factor=exp2((float(group)-48.f)/56.f);
    float dx=(float(lane)-64.f)*(1.f/384.f);
    float3 c=0;
    for(int j=0;j<128;j++){
        float x=((float(j)+.5f)/128.f-.5f)*min(1.f,factor);
        float p=(x-dx)/factor;
        float3 l=path.sample(px,float2((.5f+p)*512.f,row)).rgb;
        float3 r=path.sample(px,float2((.5f+x)*512.f,row+1.f)).rgb;
        c+=float3(dot(l,l),dot(r,r),dot(l,r));
    }
    float ratio=path.read(uint2(0,row>2.f?5:2)).y;
    float loss=1.f-smoothstep(.20f,.34f,ratio);
    float score=c.z*rsqrt(max(c.x*c.y,.0001f))-.42f*abs(dx)-(.019f+.058f*loss+.16f*(1.f-smoothstep(.09f,.18f,ratio)))*abs(log2(factor));
    threadgroup float2 best[128];
    best[lane]=float2(score,dx);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=64;d;d>>=1){
        if(lane<d&&best[lane+d].x>best[lane].x)best[lane]=best[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if(lane==0)scores.write(float4(best[0],factor,b?2.f:1.f),uint2(group,0));
}
