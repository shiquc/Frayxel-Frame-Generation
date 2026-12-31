#include <metal_stdlib>
using namespace metal;
#ifndef CINEMA_MODEL_GAIN
#define CINEMA_MODEL_GAIN 1.0f
#endif
#ifndef CINEMA_PROTECT
#define CINEMA_PROTECT 0
#endif
#ifndef CINEMA_LINE
#define CINEMA_LINE 0
#endif
#ifndef CINEMA_GATE
#define CINEMA_GATE 0
#endif
/* CINEMA_WEIGHTS */

struct Info { uint2 size; uint2 unused; };
struct LK { float2 displacement; float3 xx_yy_xy; float drift; };
struct Local { float2 small, wide; float3 tensor; float3 costs; float drift, grain; };

constexpr sampler bilinear(coord::normalized,filter::linear,address::clamp_to_edge);
constexpr sampler pixelLinear(coord::pixel,filter::linear,address::clamp_to_edge);

inline float2 lum(texture2d<float> tex, float2 p) {
    return tex.sample(pixelLinear,p).xy;
}
inline float2 channel(float2 p, bool reverse) {
    return reverse ? p.yx : p;
}
inline float2 vdir(float4 pix, bool reverse) {
    return reverse ? pix.zw : pix.xy;
}
inline float2 masklift(float2 v, float k) { return clamp(v,-k,k); }

inline LK solve(texture2d<float> l, float2 p, float2 init, float spacing, bool reverse) {
    float2 gradient=0, diag=0, rhs=0;
    float xy=0., sum=0.;
    for (int y=-1; y<=1; y++) for (int x=-1; x<=1; x++) {
        float2 a=p+float2(x,y)*spacing, b=a+init;
        float d=channel(lum(l,a),reverse).x-channel(lum(l,b),reverse).y;
        const float2 hx=float2(1,0),hy=float2(0,1);
        float2 ix=(lum(l,a+hx)-lum(l,a-hx));
        float2 iy=(lum(l,a+hy)-lum(l,a-hy));
        float2 jx=(lum(l,b+hx)-lum(l,b-hx));
        float2 jy=(lum(l,b+hy)-lum(l,b-hy));
        float2 grad=float2(channel(ix,reverse).x+channel(jx,reverse).y,
                           channel(iy,reverse).x+channel(jy,reverse).y)*.25f;
        gradient+=grad;
        diag+=grad*grad;
        xy+=grad.x*grad.y;
        rhs+=grad*d;
        sum+=d;
    }
    diag-=gradient*gradient*(1.f/9);
    xy-=gradient.x*gradient.y*(1.f/9);
    rhs-=gradient*sum*(1.f/9);
    float2 reg=diag+.00009;
    float det=max(reg.x*reg.y-xy*xy,1e-9f);
    LK result;
    result.displacement=masklift((reg.yx*rhs-xy*rhs.yx)/det,2.5f);
    result.xx_yy_xy=float3(diag,xy);
    result.drift=sum*(1.f/9);
    return result;
}

inline float cost(texture2d<float> l, float2 p, float2 delta, bool reverse) {
    float mean=0, ss=0;
    for (int y=-1; y<=1; y++) for (int x=-1; x<=1; x++) {
        float2 a=p+float2(x,y)*3.0;
        float d=channel(lum(l,a),reverse).x-channel(lum(l,a+delta),reverse).y;
        mean+=d;ss+=d*d;
    }
    return sqrt(max((ss-mean*mean*(1.f/9))*(1.f/9),0.f));
}

inline float2 median5(float2 a,float2 b,float2 c,float2 d,float2 e) {
    float2 lo=min(a,b), hi=max(a,b);
    float2 low=min(c,d), high=max(c,d);
    float2 u=min(hi,high);
    float2 v=max(lo,low);
    return clamp(e,min(u,v),max(u,v));
}

inline float sigmoid(float x) {
    return 1.f/(1.f+fast::exp(-x));
}

inline float2 estimate(texture2d<float> l,
                       texture2d<float> vectors,
                       float2 p, uint2 gid, uint2 size,
                       float4 basePair, float4 meanPair, float4 medianPair,
                       float4 nearE, float4 nearW, float4 nearN, float4 nearS,
                       bool reverse, float pairGain) {
    float2 original=vdir(basePair,reverse);
    LK first=solve(l,p,0,3.f,reverse);
    float2 small=first.displacement+solve(l,p,first.displacement,3.f,reverse).displacement;
    float2 wide=solve(l,p,0,7.f,reverse).displacement;
    float3 tensor=first.xx_yy_xy;
    float r0=cost(l,p,0,reverse);
    float rl=cost(l,p,small,reverse);
    float rb=cost(l,p,original,reverse);
    float2 wh=float2(vectors.get_width(),vectors.get_height());
    float2 cycle=original+vdir(vectors.sample(bilinear,(p+original)/(wh*4)),!reverse);
    float spread=length(vdir(nearE,reverse)-original)+length(vdir(nearW,reverse)-original)
                +length(vdir(nearN,reverse)-original)+length(vdir(nearS,reverse)-original);
    float2 g=max(tensor.xy,0.f);
    float2 cond=max(g-tensor.z*tensor.z/(g.yx+.00009f),0.f);
    float2 pairAt=l.read(gid*4).xy;
    bool interior=all(p-.5f>7.f)&&all(p-.5f<float2(size)-8.f);
#if CINEMA_VERSION == 2
    float2 priorDelta=solve(l,p,original,3.f,reverse).displacement;
    float rbd=cost(l,p,original+priorDelta,reverse);
#endif
    float data[CINEMA_INPUT] = {
        original.x*.25f, original.y*.25f, small.x*.25f, small.y*.25f,
        vdir(meanPair,reverse).x*.25f, vdir(meanPair,reverse).y*.25f,
        vdir(medianPair,reverse).x*.25f,vdir(medianPair,reverse).y*.25f,
        r0*24,rl*24,rb*24,sqrt(g.x)*4,sqrt(g.y)*4,tensor.z*10,sqrt(cond.x)*4,sqrt(cond.y)*4,
        cycle.x*.25f,cycle.y*.25f,spread*.0625f,wide.x*.25f,wide.y*.25f,
        abs(pairAt.x-pairAt.y)*16,first.drift*18,float(interior),
#if CINEMA_VERSION == 2
        priorDelta.x*.25f,priorDelta.y*.25f,rbd*24,
#endif
    };
    for (uint i=0;i<CINEMA_INPUT;i++) data[i]=clamp(data[i],-6.0f,6.0f);
    float h1[CINEMA_HIDDEN],h2[CINEMA_HIDDEN];
    for (uint j=0;j<CINEMA_HIDDEN;j++) {
        float v=b0[j];
        for (uint i=0;i<CINEMA_INPUT;i++) v+=data[i]*w0[j*CINEMA_INPUT+i];
        h1[j]=max(0.,v);
    }
    for (uint j=0;j<CINEMA_HIDDEN;j++) {
        float v=b1[j];
        for (uint i=0;i<CINEMA_HIDDEN;i++) v+=h1[i]*w1[j*CINEMA_HIDDEN+i];
        h2[j]=max(0.,v);
    }
    float4 z=float4(b2[0],b2[1],b2[2],b2[3]);
#if CINEMA_VERSION == 2
    float z5=b2[4];
#endif
    for (uint i=0;i<CINEMA_HIDDEN;i++) {
#if CINEMA_VERSION == 2
        z5+=h2[i]*w2[4*CINEMA_HIDDEN+i];
#endif
        z+=h2[i]*float4(w2[i],w2[CINEMA_HIDDEN+i],w2[2*CINEMA_HIDDEN+i],w2[3*CINEMA_HIDDEN+i]);
    }
    float2 local=mix(small,wide,sigmoid(z.y));
#if CINEMA_VERSION == 2
    float2 prior=original+sigmoid(z5)*priorDelta;
    float2 delta=(prior-original)+sigmoid(z.x)*(local-prior)+.65f*tanh(z.zw);
#else
    float2 delta=sigmoid(z.x)*(local-original)+.8f*tanh(z.zw);
#endif
    float gain=CINEMA_MODEL_GAIN*pairGain;
#if CINEMA_PROTECT >= 1
    // High-frequency content and textures on fast motion can make a local
    // linear solve appear plausible even when the baseline finds a much
    // stronger correspondence. Require a competitive local match.
    float strength=smoothstep(.012f,.06f,r0);
    float preferOriginal=smoothstep(.12f,.65f,(rl-rb)/max(.016f,r0));
    gain*=1-strength*preferOriginal;
#endif
#if CINEMA_PROTECT >= 3
    float benefit=(rb-rl)/max(.01f,r0);
    float colorEvidence=smoothstep(-.32f,.0f,benefit);
    gain*=mix(.36f,1.f,colorEvidence);
#endif
#if CINEMA_PROTECT >= 2
    float priorSpeed=length(vdir(meanPair,reverse));
    float motionScale=smoothstep(4.5f,10.5f,priorSpeed);
    float poorLocal=smoothstep(.035f,.075f,rl);
    gain*=1-motionScale*poorLocal;
#endif
    return original+gain*delta;
}

#if CINEMA_LINE
// The long profile provides only motion normal to the line. Compare against
// the local solution. In mode 3 bound tangential drift on supported lines.
inline float2 lineCorrection(texture2d<float> luma, float2 p, float2 prior,
                             float4 sx, float4 sy, bool reverse) {
    bool horizontal=sy.y>sx.y;
    float4 match=horizontal?sy:sx;
    const float2 n=horizontal?float2(0,1):float2(1,0), t=n.yx;
    float delta=match.x+dot(match.zw,p/float2(luma.get_width(),luma.get_height())-.5f);
    const float shift=reverse?-delta:delta;
    float2 target=prior+n*(shift-dot(prior,n));
#if CINEMA_LINE == 3
    target=shift*n+t*clamp(dot(prior,t),-4.f,4.f);
#endif
    float2 energy=0;
    constexpr float minEnergy=.003f;
    float e0=0,e1=0, ea=0,eb=0,ab=0;
    for (int j=-1;j<=1;++j) for(int i=-2;i<=2;++i) {
        float2 x=p+float(j)*4.f*t+float(i)*2.f*n;
        float2 sa=lum(luma,x+n)-lum(luma,x-n);
        float2 ta=lum(luma,x+t)-lum(luma,x-t);
        float a=channel(sa,reverse).x, at=channel(ta,reverse).x;
        float2 y=x+target, z=x+prior;
        float b=channel(lum(luma,y+n)-lum(luma,y-n),reverse).y;
        float c=channel(lum(luma,z+n)-lum(luma,z-n),reverse).y;
        e0+=(a-c)*(a-c);e1+=(a-b)*(a-b);
        ea+=a*a;eb+=b*b;ab+=a*b;
        energy+=float2(a*a,at*at);
    }
    float anisotropy=smoothstep(.55f,1.85f,energy.x/max(minEnergy,energy.y));
    float corr=ab*rsqrt(max(ea*eb,1e-7f));
    float better=smoothstep(.04f,.38f,(e0-e1)/max(minEnergy,e0));
#if CINEMA_LINE == 2 || CINEMA_LINE == 3
    // Similar costs can occur when a local vector locks on to an adjacent
    // identical slat. Trust a supported long profile only on strong lines.
    float edge=smoothstep(.0025f,.016f,min(ea,eb));
    float matchQuality=smoothstep(.03f,.56f,corr);
    float gain=match.y*anisotropy*edge*matchQuality*mix(.92f,1.f,better);
#else
    float gain=match.y*anisotropy*smoothstep(.40f,.76f,corr)*better;
#endif
    return mix(prior,target,gain);
}
#endif

kernel void refineCinemaFlow(constant Info &info [[buffer(0)]],
                      texture2d<float> vectors [[texture(0)]],
                      texture2d<float> luma [[texture(1)]],
                      texture2d<float,access::write> nextVectors [[texture(2)]],
#if CINEMA_GATE
                      texture2d<float,access::read> gate [[texture(3)]],
#endif
#if CINEMA_LINE
                      texture2d<float,access::read> cinemaLines [[texture(4)]],
#endif
                      uint2 gid [[thread_position_in_grid]]) {
    uint2 maxId=uint2(vectors.get_width(),vectors.get_height())-1u;
    if (any(gid>maxId)) return;
    float4 c=vectors.read(gid);
    float pairGain=1;
#if CINEMA_GATE
    pairGain=gate.read(uint2(0)).x;
#endif
#if CINEMA_LINE
    const float4 sx=cinemaLines.read(uint2(0,0)),sy=cinemaLines.read(uint2(1,0));
    bool lineMatch=max(sx.y,sy.y)>.006f;
#else
    const bool lineMatch=false;
#endif
    if (c.x>=16384.0 || (pairGain<=.0001f && !lineMatch)) {
        nextVectors.write(c,gid);
        return;
    }
    uint2 lo=uint2(max(int2(gid)-1,int2(0))), hi=min(gid+1,maxId);
    float4 e=vectors.read(uint2(hi.x,gid.y));
    float4 w=vectors.read(uint2(lo.x,gid.y));
    float4 n=vectors.read(uint2(gid.x,lo.y));
    float4 s=vectors.read(uint2(gid.x,hi.y));
    float4 a=(c+e+w+n+s+vectors.read(lo)+vectors.read(hi)
         +vectors.read(uint2(lo.x,hi.y))+vectors.read(uint2(hi.x,lo.y)))*(1.f/9);
    float4 m=float4(median5(c.xy,e.xy,w.xy,n.xy,s.xy),median5(c.zw,e.zw,w.zw,n.zw,s.zw));
    float2 p=min(float2(gid)*4+2.0f,float2(info.size)-.5f);
    float2 f=c.xy,b=c.zw;
    if (pairGain>.0001f) {
        f=estimate(luma,vectors,p,gid,info.size,c,a,m,e,w,n,s,false,pairGain);
        b=estimate(luma,vectors,p,gid,info.size,c,a,m,e,w,n,s,true,pairGain);
    }
#if CINEMA_LINE
    if (lineMatch) {
        f=lineCorrection(luma,p,f,sx,sy,false);
        b=lineCorrection(luma,p,b,sx,sy,true);
    }
#endif
    nextVectors.write(float4(f,b),gid);
}
