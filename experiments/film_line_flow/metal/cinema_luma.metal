#define CINEMA_FILTER 4
#include <metal_stdlib>
using namespace metal;
#ifndef CINEMA_FILTER
#define CINEMA_FILTER 1
#endif

inline float2 pairLuma(texture2d<float> a, texture2d<float> b, int2 p, uint2 size) {
    uint2 u=uint2(clamp(p,int2(0),int2(size)-1));
    const float3 w=float3(.299,.587,.114);
    return float2(dot(a.read(u).rgb,w),dot(b.read(u).rgb,w));
}

kernel void luminance(constant uint2 &size [[buffer(0)]],
                      texture2d<float> imageA [[texture(0)]], texture2d<float> imageB [[texture(1)]],
                      texture2d<float,access::write> fineLuma [[texture(2)]],
                      texture2d<float,access::write> halfLuma [[texture(3)]],
                      texture2d<float,access::write> halfSource [[texture(4)]],
                      uint2 tid [[thread_position_in_grid]]) {
    if (any(tid*2>=size)) return;
    float2 p[4][4];
    for (int y=0; y<4; y++) for (int x=0; x<4; x++)
        p[y][x]=pairLuma(imageA,imageB,int2(tid)*2+int2(x-1,y-1),size);
    float2 avg=0;
    const float w[3]={1.0,2.0,1.0};
    for (int y=1; y<=2; y++) for (int x=1; x<=2; x++) {
        float2 center=p[y][x], z=center;
#if CINEMA_FILTER == 1
        float2 cross=(p[y-1][x]+p[y+1][x]+p[y][x-1]+p[y][x+1])*.25;
        float2 d=max(abs(p[y-1][x]-p[y+1][x]),abs(p[y][x-1]-p[y][x+1]));
        float2 allow=1-smoothstep(float2(.034),float2(.13),d);
        z=mix(center,mix(cross,center,.30),allow);
#elif CINEMA_FILTER == 2
        float2 a=0,b=0;
        for (int dy=-1;dy<=1;dy++) for(int dx=-1;dx<=1;dx++) {
            float wb=w[dy+1]*w[dx+1];
            float2 val=p[y+dy][x+dx];
            float2 ww=wb*(1-smoothstep(float2(.05),float2(.145),abs(val-center)));
            a+=ww*val; b+=ww;
        }
        z=a/b;
#elif CINEMA_FILTER == 3
        float2 horizontal=abs(p[y][x-1]-p[y][x+1]);
        float2 vertical=abs(p[y-1][x]-p[y+1][x]);
        float2 a=(p[y][x-1]+p[y][x+1])*.5;
        float2 b=(p[y-1][x]+p[y+1][x])*.5;
        float2 wx=1-smoothstep(float2(.025),float2(.12),max(horizontal,abs(a-center)));
        float2 wy=1-smoothstep(float2(.025),float2(.12),max(vertical,abs(b-center)));
        z=(center+wx*a+wy*b)/(1+wx+wy);
#elif CINEMA_FILTER == 4
        z=.50*center+.125*(p[y-1][x]+p[y+1][x]+p[y][x-1]+p[y][x+1]);
#endif
        uint2 pos=tid*2+uint2(x-1,y-1);
        if (all(pos<size)) fineLuma.write(z.xyyy,pos);
        avg+=float2(half2(z));
    }
    halfLuma.write((avg*.25).xyyy,tid);
    halfSource.write((avg*.25).xyyy,tid);
}
