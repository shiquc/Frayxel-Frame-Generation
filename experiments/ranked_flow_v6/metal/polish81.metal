// Robust local re-estimation and sub-pixel refinement at the endpoint grid.
// Neighbors vote for actual hypotheses, never for the mean of two layers.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
constexpr sampler cell(coord::pixel,filter::nearest,address::clamp_to_edge);
inline float2 select81(float4 v,int s){return s?v.zw:v.xy;}
inline float2 dir81(int i){return float2(i%3-1,i/3-1);}
inline float cost81(texture2d<float> lum,float2 q,int s,thread float *a){
    float c=0;
    for(int i=0;i<9;i++){
        float error=abs(a[i]-lum.sample(px,q+dir81(i)*2.f)[1-s]);
        c+=min(.12f,error)*(i==4?2.f:1.f);
    }
    return c;
}
inline float2 robust81(texture2d<float> lum,texture2d<float> field,texture2d<float> raw,
                      float2 g,float2 p,int s){
    float2 v[11];float a[9];
    for(int i=0;i<9;i++){
        v[i]=select81(field.sample(cell,g+dir81(i)),s);
        a[i]=lum.sample(px,p+dir81(i)*2.f)[s];
    }
    v[9]=select81(raw.sample(cell,g),s);
    v[10]=float2(0);
    float2 best=v[9];float lowest=100.f;
    for(int j=0;j<11;j++){
        int k=j==0?9:j==10?10:j-1;
        if(j && length_squared(v[k]-v[9])<.01f)continue;
        float2 d=v[k];
        float2 q=p+d;
        float support=0;
        for(int i=0;i<9;i++){
            float r=length_squared(v[i]-d);
            support+=r/(r+4.f);
        }
        float2 back=select81(field.sample(px,q*.25f),1-s);
        float cycle=length(d+back)/(1.f+.06f*length(d));
        float fit=cost81(lum,q,s,a);
        float energy=fit+.018f*support+.08f*cycle/(1.f+cycle)+.00028f*length(d);
        if(k==9)energy-=.032f;
        if(k==4)energy-=.016f;
        if(energy<lowest){best=d;lowest=energy;}
    }
    float c=cost81(lum,p+best,s,a);
    if(c>.004f){
        float2 correction=0;
        for(int t=0;t<2;t++){
            float2 axis=t?float2(0,1):float2(1,0);
            float m=cost81(lum,p+best-axis,s,a);
            float n=cost81(lum,p+best+axis,s,a);
            correction[t]=clamp(.5f*(m-n)/max(.012f,m+n-2.f*c),-.85f,.85f);
        }
        if(cost81(lum,p+best+correction,s,a)+.0015f<c)best+=correction;
    }
    return best;
}
kernel void polish81(texture2d<float> lum [[texture(0)]],texture2d<float> field [[texture(1)]],
 texture2d<float> raw [[texture(2)]],texture2d<float,access::write> dst [[texture(3)]],
 texture2d<float> mapping [[texture(4)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(dst.get_width(),dst.get_height())))return;
    float4 c=field.read(gid);
    if(c.x>=16384.f||mapping.read(uint2(0)).y>.5f){dst.write(c,gid);return;}
    if(all(c==0.f)&&all(raw.read(gid)==0.f)){dst.write(c,gid);return;}
    float2 g=float2(gid)+.5f,p=min(g*4.f,float2(lum.get_width(),lum.get_height())-.5f);
    float2 a=robust81(lum,field,raw,g,p,0);
    float2 b=robust81(lum,field,raw,g,p,1);
    dst.write(float4(a,b),gid);
}
