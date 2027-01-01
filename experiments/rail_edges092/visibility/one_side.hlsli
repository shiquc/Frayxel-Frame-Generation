// The lateral sample may be on a static overlay rather than the moving
// surface. Require a stationary, high contrast pattern before replacing it.
// Keep both sides for slower pans and for motion beyond the nearer probes.
    bool stillLo = all(lo == 0);
    bool stillHi = all(hi == 0);
    float2 normalPair = float2(dot(mid.xy,axis),dot(mid.zw,axis));
    float speedMin = min(abs(normalPair.x),abs(normalPair.y));
    float speedMax = max(abs(normalPair.x),abs(normalPair.y));
    [branch] if (stillLo != stillHi && speedMin >= 8 && speedMax <= 16 &&
                 abs(normalPair.x + normalPair.y) < 1.5f) {
        float2 toward = stillLo ? side : -side;
        float2 fixedPoint = anchor - toward;
        float2 tap = fixedPoint + 4.f * axis;
        [branch] if (!outside(fixedPoint) && !outside(tap)) {
            float3 a = imageA[uint2(fixedPoint)].rgb;
            float3 b = imageA[uint2(tap)].rgb;
            bool locked = all(abs(a-imageB[uint2(fixedPoint)].rgb) < .01f) &&
                          all(abs(b-imageB[uint2(tap)].rgb) < .01f);
            [branch] if (locked && any(abs(a-b) > .20f)) {
                float4 v1 = atGrid(anchor + toward*(1.f/6.f));
                float4 v2 = atGrid(anchor + toward*(1.f/3.f));
                float4 diff = mid-v1;
                float2 err = float2(dot(diff.xy,diff.xy),dot(diff.zw,diff.zw));
                float4 w = (1.f-smoothstep(1.f,16.f,err)).xxyy;
                float4 med = clamp(mid,min(v1,v2),max(v1,v2));
                float4 keep = abs(axis.xyxy);
                v = lerp(v,med*keep,w);
                lo = lerp(lo,v1*keep,w);
                hi = lerp(hi,v2*keep,w);
            }
        }
    }
