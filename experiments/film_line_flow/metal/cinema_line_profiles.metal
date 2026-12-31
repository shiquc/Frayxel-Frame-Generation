#include <metal_stdlib>
using namespace metal;

#ifndef CINEMA_LINE
#define CINEMA_LINE 0
#endif
// Match a bank of short line profiles in the two endpoints. A tangent average
// reduces film grain and lets a nearly straight slat survive a short occlusion.
enum : uint { tilesX=8, tilesY=6, tileCount=tilesX*tilesY };
enum : int { span=160, radius=36, shifts=2*radius+1, support=80, first=(span-support)/2 };
constexpr sampler pixelSmp(coord::pixel, filter::linear, address::clamp_to_edge);

kernel void cinemaLineProfiles(texture2d<float> luma [[texture(0)]],
       texture2d<float,access::write> evidence [[texture(1)]],
       uint tile [[threadgroup_position_in_grid]], uint lane [[thread_index_in_threadgroup]]) {
    const uint axis=tile/tileCount;
    const uint k=tile%tileCount;
    const float2 n=axis?float2(0,1):float2(1,0), t=n.yx;
    const float2 size=float2(luma.get_width(),luma.get_height());
    const float2 p=(float2(k%tilesX,k/tilesX)+.5f)*size/float2(tilesX,tilesY);
    const float2 q=p+(float(lane)-.5f*float(span-1))*n;
    threadgroup float2 dx[span];
    threadgroup float2 grad[span];
    float2 a=0, diff=0;
    for (int j=-8;j<=8;j+=4) {
        const float2 qp=q+float(j)*t;
        a+=luma.sample(pixelSmp,qp+n).xy-luma.sample(pixelSmp,qp-n).xy;
    }
    diff=luma.sample(pixelSmp,q+t).xy-luma.sample(pixelSmp,q-t).xy;
    dx[lane]=a*.10f; grad[lane]=diff*.5f;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lane>=shifts) return;
    int d=int(lane)-radius;
    float xx=0, yy=0, xy=0, tx=0, ty=0, ac=0, ax=0;
    for (int i=first;i<first+support;++i) {
        float x=dx[i].x, y=dx[i+d].y;
        xx+=x*x; yy+=y*y; xy+=x*y;
        tx+=grad[i].x*grad[i].x; ty+=grad[i+d].y*grad[i+d].y;
        float z=dx[i+abs(d)].x;
        ax+=z*z; ac+=x*z;
    }
    // Reject flat blocks and blocks with comparable tangent variation. Exclude
    // the first/last normal windows if they mostly see the clamped borders.
    float strength=smoothstep(.010f,.031f,sqrt(min(xx,yy)/float(support)));
    float anisotropy=smoothstep(1.45f,3.0f,sqrt((xx+yy)/max(.0003f,tx+ty)));
    float valid=float(dot(p,n)>32.f && dot(size-p,n)>32.f);
    float corr=xy*rsqrt(max(5e-8f,xx*yy));
    float periodicity=ac*rsqrt(max(5e-8f,xx*ax));
    evidence.write(float4(corr,strength*anisotropy*valid,periodicity,0),uint2(lane,tile));
}

kernel void cinemaLineConsensus(texture2d<float,access::read> evidence [[texture(0)]],
       texture2d<float,access::write> lines [[texture(1)]],
       uint axis [[threadgroup_position_in_grid]], uint lane [[thread_index_in_threadgroup]]) {
    threadgroup float r[shifts], coverage[shifts];
    // Cache the repeated-line support after the evidence texture has rounded
    // each profile. This keeps the precision of the reference computation.
    threadgroup float period[tileCount];
    if (lane<tileCount) {
        float maximum=0;
        for (uint d=4;d<=radius;++d) {
            maximum=max(maximum,evidence.read(uint2(d+radius,axis*tileCount+lane)).z);
        }
        period[lane]=smoothstep(.29f,.57f,maximum);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lane<shifts) {
        float v=0, z=0;
        for (uint i=0;i<tileCount;++i) {
            const uint row=axis*tileCount+i;
            float2 e=evidence.read(uint2(lane,row)).xy;
            float w=e.y*period[i];
            v+=w*e.x;
            z+=w;
        }
        r[lane]=v/max(z,.01f);
        coverage[lane]=z/float(tileCount);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lane!=0) return;
    uint best=radius;
    // Refine nearby peaks before comparing displacements. Discrete maxima can
    // penalize the right slat simply because its motion is between pixels.
    float peak=-2.f, runner=-2.f, shift=0;
    for (uint d=1;d<shifts-1;++d) {
        float c=r[d], left=r[d-1], right=r[d+1];
        if (c<left || c<right) continue;
        float sub=clamp(.5f*(right-left)/max(.005f,2.f*c-left-right),-.5f,.5f);
        float refined=c+.25f*(right-left)*sub;
        if (refined>peak) {
            runner=peak; peak=refined; best=d; shift=float(d)-float(radius)+sub;
        } else runner=max(runner,refined);
    }
    float other=max(runner,max(r[0],r[shifts-1]));
    float z=coverage[best];
    float margin=peak-other;
    float reliable=smoothstep(.24f,.46f,z)*smoothstep(.52f,.73f,peak)
                 *smoothstep(.012f,.045f,margin);
    // Search past the correction range so that a large pan can veto a
    // neighboring-slat alias. Only slow motions receive a correction.
    if (reliable<.002f || abs(shift)>19.5f) {
        lines.write(float4(0),uint2(axis,0));
        return;
    }
    // Fit the displacement normal to the line as an affine function of
    // screen position. The local peak may move at most two pixels away.
    float3 a=0,b=0,h=0, rhs=0;
    for (uint i=0;i<tileCount;++i) {
        uint row=axis*tileCount+i;
        uint j=best;
        float high=-2;
        for (int u=max(1,int(best)-2);u<=min(shifts-2,int(best)+2);++u) {
            float dist=float(u)-float(radius)-shift;
            float v=evidence.read(uint2(u,row)).x-.030f*dist*dist;
            if (v>high) {j=uint(u);high=v;}
        }
        float3 e=evidence.read(uint2(j,row)).xyz;
        float l=evidence.read(uint2(j-1,row)).x, r1=evidence.read(uint2(j+1,row)).x;
        float v=float(j)-float(radius)+clamp(.5f*(r1-l)/max(.005f,2*e.x-l-r1),-.5f,.5f);
        float wt=e.y*smoothstep(.55f,.85f,e.x)*(1-smoothstep(1.3f,2.3f,abs(v-shift)));
        float3 p=float3(1.f,(float2(i%tilesX,i/tilesX)+.5f)/float2(tilesX,tilesY)-.5f);
        a+=wt*p;b+=wt*p.y*p;h+=wt*p.z*p;
        rhs+=wt*(v-shift)*p;
    }
    a.x+=1.5f;b.y+=.21f;h.z+=.21f;
    float det=dot(a,cross(b,h));
    float3 fit=float3(dot(rhs,cross(b,h)),dot(rhs,cross(h,a)),dot(rhs,cross(a,b)))/max(det,.00001f);
    fit=clamp(fit,-float3(.75f,3.f,3.f),float3(.75f,3.f,3.f));
    reliable*=smoothstep(5.f,13.f,a.x);
    lines.write(float4(shift+fit.x,reliable,fit.yz),uint2(axis,0));
}
