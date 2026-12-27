    // Each cell reads a single high-confidence two-frame silhouette.
    uint2 tile = id / COMPONENT_TILE;
    float4 rigid = hudMotion.Load(int3(tile.x*2+1, tile.y, 0));
#ifdef SOFT_GATE
    // A small sampling ambiguity does not establish independent motion.
    [branch] if (rigid.z > 0.70 && dot(rigid.xy,rigid.xy)>=9) {
#else
    [branch] if (rigid.z > 0.70 && any(rigid.xy != 0)) {
#endif
        float4 box = hudMotion.Load(int3(tile.x*2, tile.y, 0));
        float2 q = float2(id) - round(PHASE.x * rigid.xy);
        float2 r = q + rigid.xy;
        [branch] if (all(q >= box.xy-2) && all(q <= box.zw+2) && !outside(q) && !outside(r)) {
            float3 ca = imageA[int2(q)].rgb, cb = imageB[int2(r)].rgb;
            float keep = min(inkValue(ca), inkValue(cb))*saturate(1-difference(ca,cb)*12);
            rgb = lerp(rgb, ca*PHASE.y+cb*PHASE.x, keep*rigid.z);
        }
    }
