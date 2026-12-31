#define CINEMA_GATE 1
#include <metal_stdlib>
using namespace metal;
#ifndef CINEMA_GATE
#define CINEMA_GATE 1
#endif

#if CINEMA_GATE >= 4
inline float2 ridgeLuma(texture2d<float,access::read> a, texture2d<float,access::read> b, int2 p) {
    const float3 weights=float3(.299f,.587f,.114f);
    return float2(dot(a.read(uint2(p)).rgb,weights),dot(b.read(uint2(p)).rgb,weights));
}
inline float2 ridgeAt(texture2d<float,access::read> a, texture2d<float,access::read> b, int2 p, int2 n) {
    float2 c=ridgeLuma(a,b,p), l=c-ridgeLuma(a,b,p-2*n), r=c-ridgeLuma(a,b,p+2*n);
    return max(min(l,r),0.f)+min(max(l,r),0.f);
}
inline float2 ridgeSpan(texture2d<float,access::read> a, texture2d<float,access::read> b, int2 p, int2 n) {
    float2 c=ridgeAt(a,b,p,n);
    // Reject broad step edges and avoid loading the long support for most pixels.
    if (all(abs(c)<.031f)) return 0.f;
    float2 hit=0.f;
    int2 t=n.yx;
    for (int s=-1;s<=1;++s) {
        float2 s0=ridgeAt(a,b,p-6*t-s*n,n), s1=ridgeAt(a,b,p+6*t+s*n,n);
        float2 s2=ridgeAt(a,b,p-12*t-2*s*n,n), s3=ridgeAt(a,b,p+12*t+2*s*n,n);
        float2 white=min(c,min(min(s0,s1),min(s2,s3)));
        float2 black=-max(c,max(max(s0,s1),max(s2,s3)));
        hit=max(hit,max(white,black));
    }
    return hit;
}
#endif

// One threadgroup per pair. Conservative global guard against suppressing
// useful coarse motion on fast scenes.
kernel void cinemaMotionGate(texture2d<float,access::read> vectors [[texture(0)]],
                       texture2d<float,access::write> gate [[texture(1)]],
#if CINEMA_GATE >= 4
                       texture2d<float,access::read> imageA [[texture(2)]],
                       texture2d<float,access::read> imageB [[texture(3)]],
#endif
                       uint t [[thread_index_in_threadgroup]]) {
    threadgroup ushort fast5[128],fast9[128], large[128];
    uint2 size=uint2(vectors.get_width(),vectors.get_height());
    ushort a=0,b=0,c=0;
    for (uint y=0;y<8;y++){
        uint k=y*128+t;
        uint2 p=uint2((float2(k%32,k/32)+.5f)*float2(size)*(1.f/32));
        float4 v=vectors.read(min(p,size-1));
        float m=max(dot(v.xy,v.xy),dot(v.zw,v.zw));
        a+=m>25; b+=m>81; c+=m>196;
    }
    fast5[t]=a; fast9[t]=b;large[t]=c;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint i=64;i>0;i>>=1){
        if(t<i){fast5[t]+=fast5[t+i];fast9[t]+=fast9[t+i];large[t]+=large[t+i];}
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    float f=float(fast5[0])*(1.f/1024),g=float(fast9[0])*(1.f/1024),h=float(large[0])*(1.f/1024);
#if CINEMA_GATE == 1 || CINEMA_GATE >= 4
    float keep=(1-smoothstep(.24f,.49f,f))*(1-smoothstep(.07f,.22f,g))*(1-smoothstep(.025f,.13f,h));
#elif CINEMA_GATE == 2
    float keep=(1-smoothstep(.17f,.34f,f))*(1-smoothstep(.032f,.14f,g))*(1-smoothstep(.015f,.075f,h));
#else
    float keep=(1-smoothstep(.12f,.26f,f))*(1-smoothstep(.023f,.08f,g))*(1-smoothstep(.009f,.04f,h));
#endif
#if CINEMA_GATE >= 4
    if (keep<.999f) {
        threadgroup ushort4 ridges[128];
        ushort4 total=0;
        int2 bounds=int2(imageA.get_width(),imageA.get_height());
        for (uint i=0;i<16;++i) {
            uint k=i*128+t;
            int2 p=clamp(int2((float2(k%64,k/64)+.5f)*float2(bounds)/float2(64,32)),int2(13),bounds-14);
            total+=ushort4(float4(ridgeSpan(imageA,imageB,p,int2(1,0)),
                                ridgeSpan(imageA,imageB,p,int2(0,1)))>.031f);
        }
        ridges[t]=total;
        threadgroup_barrier(mem_flags::mem_threadgroup);
        for (uint i=64;i>0;i>>=1) {
            if (t<i) ridges[t]+=ridges[t+i];
            threadgroup_barrier(mem_flags::mem_threadgroup);
        }
        float4 r=float4(ridges[0])*(1.f/2048.f);
        float vertical=min(r.x,r.y), horizontal=min(r.z,r.w);
        // Require numerous ridges in both endpoints, dominantly in one direction.
        float dominant=max(vertical,horizontal);
        float axis=smoothstep(.008f,.02f,dominant-min(vertical,horizontal));
#if CINEMA_GATE == 4
        float rescue=smoothstep(.014f,.026f,vertical)*.96f;
#else
        float rescue=max(smoothstep(.0105f,.021f,vertical)*.98f,smoothstep(.031f,.055f,horizontal)*.88f);
#endif
        keep=max(keep,rescue*axis);
    }
#endif
    if(t==0){
        gate.write(float4(keep,f,g,h),uint2(0));
    }
}
