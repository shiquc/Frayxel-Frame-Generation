// Local one-dimensional correspondence in the destination coordinate system.
// u points to (u-d-shift)/scale in A and u+d in B. The regularizer anchors
// ambiguous repeats to the profile estimate instead of matching by color alone.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
kernel void elastic81(texture2d<float> path [[texture(0)]],texture2d<float> affine [[texture(1)]],
 texture2d<float,access::write> mapping [[texture(2)]],
 uint lane [[thread_index_in_threadgroup]],uint group [[threadgroup_position_in_grid]]) {
    float4 f=affine.read(uint2(0));
    if(group==0 && lane==0)mapping.write(f,uint2(0));
    if(f.y<.5f)return;
    float row=f.y<1.5f?.5f:3.5f;
    float u=float(group)+.5f-256.f;
    float r=float(lane)-32.f;
    float E=0.f;
    for(int i=-10;i<=10;i++){
        float x=u+i;
        float3 a=path.sample(px,float2(256.f+(x-r-f.w*512.f)/f.z,row)).rgb;
        float3 b=path.sample(px,float2(256.f+x+r,row+1)).rgb;
        E+=min(1.f,dot(abs(a-b),float3(1.31f)));
    }
    E+=.16f*abs(r);
    threadgroup float2 match[64];
    match[lane]=float2(E,r);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=32;d;d>>=1){
        if(lane<d && match[lane+d].x<match[lane].x)match[lane]=match[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if(!lane)mapping.write(float4(match[0].y/512.f,0,0,0),uint2(group,1));
}
