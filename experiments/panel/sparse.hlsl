// Look for pairs of stationary horizontal borders and restrict any overwrite
// to their span. The full-resolution flow and the original output are intact
// wherever there is no support for separating a fixed component.
groupshared uint topLine, bottomLine;
groupshared float2 lineAverage[64];

[numthreads(64,1,1)]
void panel(uint2 tile : SV_GroupID, uint lane : SV_GroupIndex) {
    if (!lane) { topLine=64; bottomLine=0; }
    int2 p = int2(tile*32)+int2(2,int(lane)-16);
    float2 a = luma[p], b = luma[p+int2(9,0)], c = luma[p+int2(18,0)];
    float2 mn = min(a,min(b,c)), mx = max(a,max(b,c));
    float2 avg = (a+b+c)/3;
    lineAverage[lane] = avg;
    GroupMemoryBarrierWithGroupSync();
    float2 d0 = lineAverage[max(int(lane)-2,0)]-avg;
    float2 d1 = lineAverage[min(lane+2,63u)]-avg;
    bool edge = max(min(d0.x,d0.y),min(d1.x,d1.y)) > 0.10 ||
                min(max(d0.x,d0.y),max(d1.x,d1.y)) < -0.10;
    if (edge && max(mx.x,mx.y)-min(mn.x,mn.y)<0.066 &&
        p.y>=0 && p.y<int(size.y) && p.x+18<int(size.x)) {
        InterlockedMin(topLine,lane);
        InterlockedMax(bottomLine,lane);
    }
    GroupMemoryBarrierWithGroupSync();
    if (bottomLine<topLine+8 || bottomLine<16 || topLine>47) return;
    if (vectors[uint2(0,0)].x>=CUT_MOTION) return;
    uint n = passValue & 7;
    uint2 pos = tile*32+uint2(lane%32,lane/32);
    for (uint y=max(16u,topLine)+lane/32; y<=min(47u,bottomLine); y+=2) {
        pos.y = tile.y*32+y-16;
        if (any(pos>=size)) continue;
        float3 ca=imageA[pos].rgb, cb=imageB[pos].rgb;
        float delta=difference(ca,cb);
        float2 center = luma[pos];
        float2 dx = abs(luma[pos+uint2(2,0)]-center)+abs(luma[int2(pos)-int2(2,0)]-center);
        float2 dy = abs(luma[pos+uint2(0,2)]-center)+abs(luma[int2(pos)-int2(0,2)]-center);
        float flat = max(dx.x+dy.x,dx.y+dy.y);
        bool stroke = delta<0.065 && min(max(dx.x,dx.y),max(dy.x,dy.y))<0.085;
        if (!stroke && (delta>0.27 || flat>0.16)) continue;
        float4 v = atGrid(pos);
        float3 ba = colorAt(pos+v.xy,true);
        float3 bb = colorAt(pos+v.zw,false);
        float3 basis = bb-ba;
        float t = saturate(dot(cb-ca,basis)/(dot(basis,basis)+0.008));
        float3 err = abs(cb-ca-t*basis);
        float trust = saturate(1-8*max(err.x,max(err.y,err.z)));
        for (uint i=1; i<n; ++i) {
            if (!(passValue & (1u<<(3+i)))) continue;
            float f = float(i)/n;
            float3 raw = lerp(ca,cb,f);
            float3 wa = colorAt(pos-f*v.xy,false);
            float3 wb = colorAt(pos-(1-f)*v.zw,true);
            float3 moving = lerp(wa,wb,f)-lerp(ba,bb,f);
            float3 result = raw + t*trust*moving;
            result = clamp(result,min(ca,cb),max(ca,cb));
            putSprite(i,pos,float4(result,1));
        }
    }
}
