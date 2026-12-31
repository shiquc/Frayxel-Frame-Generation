#include <metal_stdlib>
using namespace metal;
constexpr sampler sn(coord::normalized,filter::linear,address::clamp_to_edge);
inline float l1(float3 x){return dot(abs(x),float3(.3333333f));}
// Compute both aperture tests. Store two color profiles for subsequent
// correlation. Use the central 58% along the tangent to ignore letterboxing.
kernel void order81(texture2d<float> A [[texture(0)]],texture2d<float> B [[texture(1)]],
 texture2d<float,access::write> path [[texture(2)]],
 uint axis [[threadgroup_position_in_grid]],uint lane [[thread_index_in_threadgroup]]){
    constexpr int count=512;
    threadgroup float3 left[count],right[count];
    threadgroup float4 stats[256];
    float4 evidence=0;
    float2 interior=0;
    for(int i=int(lane);i<count;i+=256){
        float3 a=0,b=0,r=0,s=0;
        for(int j=0;j<9;j++){
            float2 p=float2((float(i)+.5f)/count,.5f+float(j-4)*.073f);
            if(axis)p=p.yx;
            // Integrate the matching descriptor over the profile bin.
            float2 stride=axis?float2(0,1):float2(1,0);
            stride*=(0.25f/512.f);
            float3 aa=(A.sample(sn,p).rgb+A.sample(sn,p-stride).rgb+A.sample(sn,p+stride).rgb)/3;
            float3 bb=(B.sample(sn,p).rgb+B.sample(sn,p-stride).rgb+B.sample(sn,p+stride).rgb)/3;
            if(j>0)evidence.xy+=float2(l1(aa-r),l1(bb-s));
            r=aa;s=bb;a+=aa;b+=bb;
        }
        left[i]=a/9;right[i]=b/9;
        path.write(float4(a/9,0),uint2(i,axis*3));
        path.write(float4(b/9,0),uint2(i,axis*3+1));
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(int i=int(lane);i<count;i+=256){
        int j=max(0,i-4);
        float2 variation=float2(l1(left[i]-left[j]),l1(right[i]-right[j]));
        evidence.zw+=variation;
        // Reject horizontal letterbox and vertical pillarbox borders.
        if(i>count/5 && i<4*count/5)interior+=variation;
    }
    stats[lane]=evidence;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=128;d>0;d/=2){
        if(lane<d)stats[lane]+=stats[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    float4 e=stats[0]/float(count);
    bool active=min(e.z,e.w)>.003f && all(e.xy/8.f < e.zw*.39f+.001f);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    float2 power=0;
    for(int i=int(lane);i<count;i+=256)power+=float2(dot(left[i],left[i]),dot(right[i],right[i]));
    stats[lane]=float4(power,interior);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=128;d>0;d/=2){
        if(lane<d)stats[lane]+=stats[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    float2 total=stats[0].xy;
    active=active && all(stats[0].zw>max(0.28f,e.zw*count*.035f));
    if(lane==0)path.write(float4(float(active),min(total.x,total.y)/max(.0001f,max(total.x,total.y)),total),uint2(0,axis*3+2));
}
