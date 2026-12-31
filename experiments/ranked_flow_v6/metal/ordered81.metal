#include <metal_stdlib>
using namespace metal;
// Enforce order in both directions. Filtering the displacement here leaves
// the original color samples untouched, even on one-pixel lines.
kernel void ordered81(texture2d<float> raw [[texture(0)]],texture2d<float,access::write> mapping [[texture(1)]],
 uint lane [[thread_index_in_threadgroup]]){
    float4 f=raw.read(uint2(0));
    if(lane==0)mapping.write(f,uint2(0));
    if(f.y<.5f)return;
    threadgroup float data[512],tmp[512];
    for(int j=0;j<2;j++){
        int x=int(lane)+j*256;
        float value=0;
        for(int d=-8;d<=8;d++)value+=raw.read(uint2(clamp(x+d,0,511),1)).x*(9-abs(d));
        data[x]=value/81.f;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(int it=0;it<7;it++){
        int d=1<<it;
        for(int j=0;j<2;j++){
            int x=int(lane)+j*256;
            float a=data[max(0,x-d)],b=data[min(511,x+d)],v=data[x];
            float l=.68f*d/512.f;
            tmp[x]=v+.5f*(clamp(v,a-l,a+l)+clamp(v,b-l,b+l)-2*v);
        }
        threadgroup_barrier(mem_flags::mem_threadgroup);
        for(int j=0;j<2;j++)data[lane+j*256]=tmp[lane+j*256];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    for(int j=0;j<2;j++){
        int x=int(lane)+j*256;
        mapping.write(float4(data[x]*(1.f-smoothstep(.83f,.98f,f.x))*0.350f,0,0,0),uint2(x,1));
    }
}
