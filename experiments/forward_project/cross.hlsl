// At a crossing, the co-located pixels at the opposite times should
// describe a different, mutually compatible surface.
float4 other = vectors[uint2(p+d+0.5)/4];
float2 before = reverse ? other.zw : localHere.zw;
float2 after  = reverse ? localHere.xy : other.xy;
if (length(before+after)>3 || speed-max(length(before),length(after))<6) return;
float2 startAt = reverse ? p+d : p;
float2 endAt = reverse ? p : p+d;
if (difference(colorAt(startAt,false),colorAt(endAt,true))>0.065) return;
