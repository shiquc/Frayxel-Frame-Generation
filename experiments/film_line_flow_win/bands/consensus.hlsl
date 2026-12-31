#include "common.hlsli"
// Row zero estimates global motion. Remaining rows pool one horizontal
// band for vertical rails, or one vertical band for horizontal rails.
uint tileIndex(uint axis, uint band, uint i) {
    if (!band) return i;
    return axis ? i*tilesX+band-1 : (band-1)*tilesX+i;
}
groupshared float r[shifts], coverage[shifts], period[tileCount];
[numthreads(96,1,1)]
void main(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint axis=group.x, band=group.y;
    uint count=band==0 ? tileCount : (axis ? tilesY : tilesX);
    if (!axis && band>tilesY) return;
    if (lane<count) {
        float maximum=0;
        for (uint d=4;d<=uint(radius);++d) {
            maximum=max(maximum,vectors[uint2(d+radius,axis*tileCount+tileIndex(axis,band,lane))].z);
        }
        period[lane]=smoothstep(.29f,.57f,maximum);
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane<uint(shifts)) {
        float v=0, z=0;
        for (uint i=0;i<count;++i) {
            const uint row=axis*tileCount+tileIndex(axis,band,i);
            float2 e=vectors[uint2(lane,row)].xy;
            float w=e.y*period[i];
            v+=w*e.x;
            z+=w;
        }
        r[lane]=v/max(z,.01f);
        coverage[lane]=z/float(count);
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane!=0) return;
    uint best=radius;
    // Refine nearby peaks before comparing displacements. Discrete maxima can
    // penalize the right slat simply because its motion is between pixels.
    float peak=-2.f, runner=-2.f, shift=0;
    for (uint d=1;d<uint(shifts-1);++d) {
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
    // A band requires a clear correlation peak and support from several tiles.
    if (band) reliable=smoothstep(.40f,.72f,z)*smoothstep(.64f,.86f,peak)
                       *smoothstep(.020f,.065f,margin);
    // Leave a six-pixel guard inside the ±36 profile search.
    if (abs(shift)>19.5f) {
        reliable*=(options==32 || options==64 || options==256) && abs(shift)<=30.f ?
            smoothstep(.025f,.075f,margin)*smoothstep(.66f,.88f,peak) : 0;
    }
    if (band || reliable<.002f) {
        dst[uint2(axis,band)]=reliable<.002f ? (float4)0 : float4(shift,reliable,0,0);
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
            float v=vectors[uint2(u,row)].x-.030f*dist*dist;
            if (v>high) {j=uint(u);high=v;}
        }
        float3 e=vectors[uint2(j,row)].xyz;
        float l=vectors[uint2(j-1,row)].x, r1=vectors[uint2(j+1,row)].x;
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
    dst[uint2(axis,0)]=float4(shift+fit.x,reliable,fit.yz);
}
