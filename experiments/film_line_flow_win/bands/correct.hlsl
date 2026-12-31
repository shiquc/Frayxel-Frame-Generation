#include "common.hlsli"
float2 channel(float2 pair, bool reverse) {return reverse ? pair.yx : pair;}
inline float2 lineCorrection(float2 p, float2 prior,
                             float4 sx, float4 sy, bool reverse) {
    bool horizontal=sy.y>sx.y;
    float4 match=horizontal?sy:sx;
    const float2 n=horizontal?float2(0,1):float2(1,0), t=n.yx;
    float delta=match.x+dot(match.zw,p/float2(imageSize)-.5f);
    const float shift=reverse?-delta:delta;

    float2 result=prior;
    [branch] if (abs(shift-dot(prior,n))>=1.5f) {
        float2 target=shift*n+t*clamp(dot(prior,t),-4.f,4.f);
        float2 energy=0;
        const float minEnergy=.003f;
        float e0=0,e1=0, ea=0,eb=0,ab=0;
        [unroll] for(int i=-2;i<=2;++i) {
            float2 x=p+float(i)*2.f*n;
            float2 sa=readLuma(x+n)-readLuma(x-n);
            float2 ta=readLuma(x+t)-readLuma(x-t);
            float a=channel(sa,reverse).x, at=channel(ta,reverse).x;
            float2 y=x+target, z=x+prior;
            float b=channel(readLuma(y+n)-readLuma(y-n),reverse).y;
            float c=channel(readLuma(z+n)-readLuma(z-n),reverse).y;
            e0+=(a-c)*(a-c);e1+=(a-b)*(a-b);
            ea+=a*a;eb+=b*b;ab+=a*b;
            energy+=float2(a*a,at*at);
        }

        e0*=3; e1*=3; ea*=3; eb*=3; ab*=3; energy*=3;
        float anisotropy=smoothstep(.55f,1.85f,energy.x/max(minEnergy,energy.y));
        float corr=ab*rsqrt(max(ea*eb,1e-7f));
        float better=smoothstep(.04f,.38f,(e0-e1)/max(minEnergy,e0));
        // Similar costs can occur when a local vector locks on to an adjacent
        // identical slat. Trust a supported long profile only on strong lines.
        float edge=smoothstep(.0025f,.016f,min(ea,eb));
        float matchQuality=smoothstep(.03f,.56f,corr);
        float gain=match.y*anisotropy*edge*matchQuality*lerp(.92f,1.f,better);
        result=lerp(prior,target,gain);
    }
    return result;
}



[numthreads(8,8,1)]
void main(uint2 gid : SV_DispatchThreadID) {
    if (any(gid >= (imageSize+3)/4)) return;
    float4 c=vectors[gid];
    float2 p=min(float2(gid)*4+2.f,float2(imageSize)-.5f);
    float4 sx=cinemaLines[uint2(0,0)],sy=cinemaLines[uint2(1,0)];
    // Do not replace an established global match on the other axis.
    if (options!=8 && max(sx.y,sy.y)<=.006f) {
        uint2 band=uint2(p*float2(tilesX,tilesY)/float2(imageSize))+1;
        sx=cinemaLines[uint2(0,band.y)];
        sy=cinemaLines[uint2(1,band.x)];
    }
    [branch] if (c.x<16384.f && max(sx.y,sy.y)>.006f) {
        c.xy=lineCorrection(p,c.xy,sx,sy,false);
        c.zw=lineCorrection(p,c.zw,sx,sy,true);
    }
    dst[gid]=c;
}
