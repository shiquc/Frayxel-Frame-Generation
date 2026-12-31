// Confidence of long-range propagation. In a dissolve, a flash or two
// unrelated animation poses, patch matches can be plentiful yet spurious.
// Measure support over a grid and require a viable inverse somewhere.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
kernel void assess81(texture2d<float> field [[texture(0)]],texture2d<float> lum [[texture(1)]],
 texture2d<float,access::write> assessment [[texture(2)]],uint lane [[thread_index_in_threadgroup]]) {
    threadgroup float4 reductions[256];
    float2 size=float2(field.get_width(),field.get_height());
    float4 total=0;
    for(int j=0;j<9;j++){
        int i=lane+j*256;
        float2 g=floor(size*(float2(i%64,i/64)+.5f)/float2(64,36))+.5f;
        float4 allV=field.sample(px,g);
        float2 a=lum.sample(px,g*4.f).xy;
        for(int side=0;side<2;side++){
            float2 v=side?allV.zw:allV.xy;
            float2 q=g+v*.25f;
            float4 b=field.sample(px,q);
            float error=length(v+(side?b.xy:b.zw));
            float data=abs(a[side]-lum.sample(px,q*4.f)[1-side]);
            float cycle=error/(1.6f+.036f*length(v));
            float active=smoothstep(.75f,5.f,length(v));
            total+=float4(active,active*smoothstep(.7f,4.f,cycle),min(error,120.f),min(data,.25f));
        }
    }
    reductions[lane]=total;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for(uint d=128;d;d/=2){
        if(lane<d)reductions[lane]+=reductions[lane+d];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if(lane==0){
        float4 r=reductions[0]/4608.f;
        float invalid=r.y/max(.1f,r.x);
        float risk=smoothstep(.45f,.72f,invalid)*smoothstep(3.f,12.f,r.z);
        assessment.write(float4(risk,invalid,r.z,r.w),uint2(0));
    }
}
