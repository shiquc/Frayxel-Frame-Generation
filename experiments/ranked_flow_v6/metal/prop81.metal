// Coarse-to-fine transfer retaining separate motion hypotheses at boundaries.
#include <metal_stdlib>
using namespace metal;
constexpr sampler bl(coord::pixel,filter::linear,address::clamp_to_edge);
constexpr sampler pt(coord::pixel,filter::nearest,address::clamp_to_edge);
inline float2 get81(float4 v,int s){return s?v.zw:v.xy;}
inline float2 delta81(int i){return float2(i%3-1,i/3-1);}
inline float refineCost(texture2d<float> lum,float2 p,int s,thread float* patch,float step){
    float r=0;
    for(int j=0;j<9;j++)r+=min(.16f,abs(lum.sample(bl,p+delta81(j)*step)[1-s]-patch[j]));
    return r;
}
inline float2 propagate81(texture2d<float> lum,texture2d<float> parent,texture2d<float> initial,
 float2 p,uint2 gid,int s,int stage){
    float step=stage==3?2.f:1.75f;
    float f[9];
    for(int i=0;i<9;i++)f[i]=lum.sample(bl,p+delta81(i)*step)[s];
    float2 g=p/(stage==3?4.f:8.f);
    float factor=stage==3?1.f:2.f;
    float2 seed=get81(initial.read(gid),s);
    float2 v0=get81(parent.sample(pt,g),s)*factor;
    float2 best=v0;
    float score=1e6f;
    float2 offset=sign(fract(g)-.5f);
    for(int i=0;i<7;i++){
        float2 w=offset*float2((i&1)!=0,(i&2)!=0);
        float2 v=i==6?float2(0):i==5?seed:i==4?get81(parent.sample(bl,g),s)*factor:get81(parent.sample(pt,g+w),s)*factor;
        float c=refineCost(lum,p+v,s,f,step)+.002f*min(4.f,length(v-v0))+.0003f*length(v);
        if(c<score){score=c;best=v;}
    }
    float2 base=best;
    score=refineCost(lum,p+base,s,f,step);
    if(score>.003f){
        for(int i=0;i<9;i++){
            float2 v=round(base)+delta81(i);
            float c=refineCost(lum,p+v,s,f,step)+.003f*length(v-base);
            if(c<score){score=c;best=v;}
        }
    }
    return best;
}
kernel void prop81(constant uint4 &info [[buffer(0)]],texture2d<float> lum [[texture(0)]],
 texture2d<float> parent [[texture(1)]],texture2d<float> initial [[texture(2)]],
 texture2d<float,access::write> out [[texture(3)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(out.get_width(),out.get_height())))return;
    float2 p=min(float2(gid)*4+2.f,float2(lum.get_width(),lum.get_height())-.5f);
    int stage=info.z;
    float2 a=propagate81(lum,parent,initial,p,gid,0,stage);
    float2 b=propagate81(lum,parent,initial,p,gid,1,stage);
    out.write(float4(a,b),gid);
}
