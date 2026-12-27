// Reject structures whose colour is already explained by the grid motion.
// Project each endpoint to the other image, independent of interpolation time.
    [branch] if (a.f1.z < 0.075 && difference(raw, (a.rgb + b.rgb)*0.5) > 0.09) {
        float4 v = atGrid(p);
        float3 fromA = colorAt(p + v.xy, true);
        float3 fromB = colorAt(p + v.zw, false);
        if (min(difference(left,fromA), difference(right,fromB)) > 0.16)
            a.rgb = b.rgb = raw;
    }
