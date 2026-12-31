#include "common.hlsli"
groupshared float2 dx[span], grad[span];
[numthreads(160,1,1)]
void main(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint tile=group.x;
    const uint axis=tile/tileCount;
    const uint k=tile%tileCount;
    const float2 n=axis?float2(0,1):float2(1,0), t=n.yx;
    const float2 size=float2(imageSize);
    const float2 p=(float2(k%tilesX,k/tilesX)+.5f)*size/float2(tilesX,tilesY);
    const float2 q=p+(float(lane)-.5f*float(span-1))*n;
    float2 a=0, diff=0;
    for (int j=-8;j<=8;j+=4) {
        const float2 qp=q+float(j)*(options==64 ? .5f : 1.f)*t;
        a+=readLuma(qp+n).xy-readLuma(qp-n).xy;
    }
    diff=readLuma(q+t).xy-readLuma(q-t).xy;
    dx[lane]=a*.10f; grad[lane]=diff*.5f;
    GroupMemoryBarrierWithGroupSync();
    if (lane>=uint(shifts)) return;
    int d=int(lane)-radius;
    float skew=0;
    float xx=0, yy=0, xy=0, tx=0, ty=0, ac=0, ax=0;
    for (int i=first;i<first+support;++i) {
        float x=dx[i].x, y=dx[i+d].y;
        skew+=x*grad[i].x+y*grad[i+d].y;
        xx+=x*x; yy+=y*y; xy+=x*y;
        tx+=grad[i].x*grad[i].x; ty+=grad[i+d].y*grad[i+d].y;
        float z=dx[i+abs(d)].x;
        ax+=z*z; ac+=x*z;
    }
    // Reject flat blocks and blocks with comparable tangent variation. Exclude
    // the first/last normal windows if they mostly see the clamped borders.
    float strength=smoothstep(.010f,.031f,sqrt(min(xx,yy)/float(support)));
    float anisotropy=smoothstep(1.45f,3.0f,sqrt((xx+yy)/max(.0003f,tx+ty)));
    // Directional gradient coupling estimates slope with no new luma reads.
    // Fade unreliable axis-aligned matches on slanted bars.
    if (options>=128) anisotropy*=1-smoothstep(.055f,.105f,abs(skew)/max(.0003f,xx+yy));
    float valid=float(dot(p,n)>32.f && dot(size-p,n)>32.f);
    float corr=xy*rsqrt(max(5e-8f,xx*yy));
    float periodicity=ac*rsqrt(max(5e-8f,xx*ax));
    dst[uint2(lane,tile)]=float4(corr,strength*anisotropy*valid,periodicity,0);
}
