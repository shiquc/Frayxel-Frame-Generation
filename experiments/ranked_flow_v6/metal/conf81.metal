// Per-endpoint confidence and appearance, computed once and reused for
// robust neighborhood fitting. Most uncertain locations are disocclusions.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
kernel void conf81(texture2d<float> lum [[texture(0)]],texture2d<float> field [[texture(1)]],
 texture2d<float,access::write> dst [[texture(2)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(dst.get_width(),dst.get_height())))return;
    float2 g=float2(gid)+.5f;
    float4 c=field.read(gid);
    float2 conf=0;
    for(int s=0;s<2;s++){
        float2 v=s?c.zw:c.xy;
        float4 b=field.sample(px,g+v*.25f);
        float2 back=s?b.xy:b.zw;
        float error=length(v+back)/(1.25f+.045f*length(v));
        float fit=0;
        for(int i=0;i<4;i++){
            float2 p=g*4.f+float2(i%2,i/2)*3.f-1.5f;
            fit+=abs(lum.sample(px,p)[s]-lum.sample(px,p+v)[1-s]);
        }
        conf[s]=1.f/(1.f+error*error)*(.3f+.7f/(1.f+fit*fit*36.f));
    }
    dst.write(float4(lum.sample(px,g*4.f).xy,conf),gid);
}
