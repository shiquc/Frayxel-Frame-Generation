// Confidence-weighted propagation in vector space, using bidirectional
// agreement, contrast and robust neighborhood consensus.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel,filter::linear,address::clamp_to_edge);
constexpr sampler cell(coord::pixel,filter::nearest,address::clamp_to_edge);
inline float2 side(float4 v,int s){return s?v.zw:v.xy;}
inline float sq(float x){return x*x;}
inline float2 fixFlow(texture2d<float> lum,texture2d<float> field,texture2d<float> confidence,float2 g,int s,int radius){
    float2 p=g*4.f;
    float a=lum.sample(px,p)[s];
    float2 center=side(field.sample(cell,g),s);
    float2 value=0;float total=0;
    float2 vectors[25];float weights[25];
    float scale=1.f+.05f*length(center);
    float ref=confidence.sample(cell,g)[s+2];

    float diff0=abs(a-lum.sample(px,p+center)[1-s]);
    if(ref>.85f && diff0<.009f && length(center)<.25f)return center;
    float stay=ref*(1.f-smoothstep(.005f,.06f,diff0));
    for(int i=0;i<25;i++){
        float2 h=g+float2(i%5-2,i/5-2)*radius;
        float2 v=side(field.sample(cell,h),s);
        float4 score=confidence.sample(cell,h);
        float2 q=h*4.f;
        float b=score[s];
        float fit=abs(a-lum.sample(px,p+v)[1-s]);
        float same=abs(a-b);

        float consistent=score[s+2];
        float diff=length(v-center);
        float w=(.01f+consistent)*(.18f+1.f/(1.f+sq(same/.066f)))*(.1f+1.f/(1.f+sq(fit/.042f)));
        w*=.65f+ref/(1.f+sq(diff/(3.f*scale)));
        if(i==12)w*=1.3f+1.6f*stay;
        value+=w*v;total+=w;
        vectors[i]=v;weights[i]=w;
    }
    float2 mean=value/total;
    float2 dominant=mean;
    float top=0;
    for(int k=0;k<5;k++){
        float2 hypothesis=vectors[6+k*3];
        float vote=0;
        for(int i=0;i<25;i++)vote+=weights[i]/(1.f+length_squared(hypothesis-vectors[i])/(4.f*scale));
        if(vote>top){top=vote;dominant=hypothesis;}
    }
    if(top>.27f*total)mean=dominant;
    for(int j=0;j<2;j++){
        float2 acc=0;float weight=0;
        for(int i=0;i<25;i++){
            float2 v=vectors[i];
            float d=length_squared(v-mean);
            float w=weights[i]/(1.f+d/((j==0?12.f:3.f)*scale));
            acc+=v*w;weight+=w;
        }
        mean=acc/weight;
    }
    float err=0,base=0;
    for(int i=0;i<5;i++){
        float2 q=p+(i==4?float2(0):float2(i%2?1:-1,i/2?1:-1)*1.65f);
        float b=lum.sample(px,q)[s];
        err+=abs(b-lum.sample(px,q+mean)[1-s]);
        base+=abs(b-lum.sample(px,q+center)[1-s]);
    }
    float delta=length(mean-center);
    if(delta>2.f && ref>.65f && err>base+.012f)return center;
    if(delta<2.f)return mix(mean,center,smoothstep(.006f,.09f,err-base)*.84f);
    if(err>base+.035f && weights[12]>.15f)return center;
    if(err>base+.155f)return center;
    return mean;
}
kernel void stable81(constant uint4& info [[buffer(0)]],texture2d<float> lum [[texture(0)]],
 texture2d<float> field [[texture(1)]],texture2d<float,access::write> dst [[texture(2)]],
 texture2d<float> mapping [[texture(3)]],texture2d<float> confidence [[texture(4)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(dst.get_width(),dst.get_height())))return;
    float4 c=field.read(gid);
    if(c.x>=16384.f||mapping.read(uint2(0)).y>.5f){dst.write(c,gid);return;}
    float2 g=float2(gid)+.5f;
    float2 a=fixFlow(lum,field,confidence,g,0,info.z);
    float2 b=fixFlow(lum,field,confidence,g,1,info.z);
    dst.write(float4(a,b),gid);
}
