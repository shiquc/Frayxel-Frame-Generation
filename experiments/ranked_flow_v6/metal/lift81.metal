// Restore the ranked pyramid motion on the original 4-pixel grid. Compare
// against full resolution FXFG so small details survive the upsampling.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
constexpr sampler pt(coord::pixel,filter::nearest,address::clamp_to_edge);
inline float2 pickSide(float4 v,int s){return s?v.zw:v.xy;}
inline float2 lift(texture2d<float> l,texture2d<float> f,float2 p,float2 orig,int s){
    float2 g=p*.125f;
    float2 prior=2.f*pickSide(f.sample(px,g),s);
    float2 base=2.f*pickSide(f.sample(pt,g),s);
    float2 v=orig;
    float score=100.f;
    float2 step=sign(fract(g)-.5f);
    float a[5];
    for(int i=0;i<5;i++)
        a[i]=l.sample(px,p+(i==4?float2(0):float2(i%2,i/2)*5.f-2.5f))[s];
    for(int k=0;k<6;k++){
        float2 d=k==0?orig:k==1?prior:k==2?base:2.f*pickSide(f.sample(pt,g+step*float2((k-2)&1,(k-2)>>1)),s);
        float cost=0;
        for(int i=0;i<5;i++){
            float2 q=p+d+(i==4?float2(0):float2(i%2,i/2)*5.f-2.5f);
            cost+=min(.14f,abs(a[i]-l.sample(px,q)[1-s]));
        }
        float cyc=length(d+2.f*pickSide(f.sample(px,(p+d)*.125f),1-s));
        cost+=.05f*cyc/(3.f+cyc)+.009f*min(length(d-base),4.f);
        if(k==0)cost-=.022f;
        if(k==1)cost-=.011f;
        if(cost<score){v=d;score=cost;}
    }
    return v;
}
kernel void lift81(texture2d<float> l [[texture(0)]],texture2d<float> f [[texture(1)]],
 texture2d<float> raw [[texture(2)]],texture2d<float,access::write> target [[texture(3)]],
 texture2d<float> mapping [[texture(4)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(target.get_width(),target.get_height())))return;
    float4 c=raw.read(gid);
    float2 p=float2(gid)*4.f+2.f;
    if(mapping.read(uint2(0)).y>.5f){target.write(2.f*f.sample(px,p*.125f),gid);return;}
    if(c.x>=16384.f){target.write(c,gid);return;}
    target.write(float4(lift(l,f,p,c.xy,0),lift(l,f,p,c.zw,1)),gid);
}
