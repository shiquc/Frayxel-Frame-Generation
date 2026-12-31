// Multi-basin search: launch one group per 32x32 tile at 1:8.
// Coarse search compares both directions from the same luminance fetches.
#include <metal_stdlib>
using namespace metal;
constexpr sampler pt(coord::pixel,filter::nearest,address::clamp_to_edge);
kernel void probe81(texture2d<float> lum [[texture(0)]],
 texture2d<float,access::write> out [[texture(1)]],
 uint2 tile [[threadgroup_position_in_grid]], uint id [[thread_index_in_threadgroup]]){
    float2 size=float2(lum.get_width(),lum.get_height());
    float2 p=min(float2(tile)*4+2.f,size-1);
    half2 ref[16];
    for(int k=0;k<16;k++)ref[k]=half2(lum.sample(pt,p+float2(k%4,k/4)*2-3.5f).xy);
    float2 best=1e4;float4 flow=0;
    for(int j=0;j<6;j++){
        int k=int(id)+j*128;
        float2 d=float2(k%32-16,k/32-12);
        // Coarser sampling in the tails, up to 224 px horizontal.
        d+=sign(d)*max(abs(d)-float2(8,7),0.f)*1.f;
        float2 q=p+d;
        if(any(q<0)||any(q>size))continue;
        half2 sad=0;
        for(int l=0;l<16;l++){
            half2 target=half2(lum.sample(pt,q+float2(l%4,l/4)*2-3.5f).yx);
            sad+=min(abs(ref[l]-target),half2(.15h));
        }
        float2 cost=float2(sad)+length(d)*.002f;
        if(cost.x<best.x)flow.xy=d;
        if(cost.y<best.y)flow.zw=d;
        best=min(cost,best);
    }
    threadgroup float2 costs[128];
    threadgroup float4 motions[128];
    costs[id]=best;motions[id]=flow;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint step=64;step;step>>=1){
        if(id<step){
            float2 t=costs[id+step];
            if(t.x<costs[id].x)motions[id].xy=motions[id+step].xy;
            if(t.y<costs[id].y)motions[id].zw=motions[id+step].zw;
            costs[id]=min(costs[id],t);
        }
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if(!id)out.write(motions[0],tile);
}
