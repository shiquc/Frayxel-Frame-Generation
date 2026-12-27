// I = F + T*B with a fixed premultiplied foreground F and scalar transmission T.
// Observe the background in the other image along each endpoint displacement.
    [branch] if (panelMask[id/32]) {
        float3 ca = imageA[id].rgb, cb = imageB[id].rgb;
        float4 motionPair = atGrid(id);
        float3 ba = colorAt(id+motionPair.xy,true);
        float3 bb = colorAt(id+motionPair.zw,false);
        float3 d = ba - bb;
        float3 signal = ca - cb;
        float t = saturate(dot(d,signal)/(dot(d,d)+0.005));
        float3 residual = signal - t*d;
        float3 fixedLayer = raw - t*(ba*PHASE.y+bb*PHASE.x);
        // Negative foreground energy or excess opacity indicates a poor fit.
        float3 error = abs(residual) + abs(fixedLayer-clamp(fixedLayer,0,1-t));
        float trust = saturate(1-6*max(error.x,max(error.y,error.z)));
        float3 bound = clamp(rgb,min(ca,cb)-0.012,max(ca,cb)+0.012);
        rgb = lerp(bound, fixedLayer + t*rgb, trust);
    }
