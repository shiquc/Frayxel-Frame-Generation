# Run after dot sourcing variants.ps1
$replace=@"
    bool stillLo = all(lo == 0);
    bool stillHi = all(hi == 0);
    [branch] if ((stillLo != stillHi) && any(abs(mid) > 3.f)) {
        float2 direction = stillLo ? side : -side;
        float4 v1 = atGrid(anchor + direction*(1.f/6.f));
        float4 v2 = atGrid(anchor + direction*(1.f/3.f));
        float4 diff = mid-v1;
        float2 err = float2(dot(diff.xy,diff.xy),dot(diff.zw,diff.zw));
        float2 agree = 1.f-smoothstep(1.f,16.f,err);
        float4 med = clamp(mid,min(v1,v2),max(v1,v2));
        float4 w = agree.xxyy;
        // TEST
    }
"@
$variants=[ordered]@{
    'inward'='v=lerp(v,med,w);lo=lerp(lo,v1,w);hi=lerp(hi,v2,w);'
    'shorten'='float4 other=stillLo?hi:lo; v=lerp(v,clamp(mid,min(other,v1),max(other,v1)),w); if(stillLo)lo=lerp(lo,v1,w);else hi=lerp(hi,v1,w);'
    'axis'='v=lerp(v,med*abs(axis.xyxy),w);lo=lerp(lo,v1*abs(axis.xyxy),w);hi=lerp(hi,v2*abs(axis.xyxy),w);'
    'tangent'='v=lerp(v,med*abs(axis.xyxy),w);'
    'pause'='return base;'
    'near'='v=med;lo=v1;hi=v2;'
}
foreach($entry in $variants.GetEnumerator()) {
    $body=$replace.Replace('// TEST',$entry.Value)
    $alt=$mid.Replace('float2 speed = float2(dot(v.xy,axis)',"$body`n    float2 speed = float2(dot(v.xy,axis)")
    Write-Fusion $entry.Key $alt
}
