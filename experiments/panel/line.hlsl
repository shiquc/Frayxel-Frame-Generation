// Project the observed background onto the line between two screen samples.
// Prefer interpolation near the endpoints and for inconsistent projections.
    [branch] if (panelMask[id/32] & (1u << (id.y & 31))) {
        float3 ca = imageA[id].rgb, cb = imageB[id].rgb;
        float3 d = cb-ca;
        float weight = saturate(dot(rgb-ca,d)/(dot(d,d)+0.001));
        float3 mapped = ca+weight*d;
        float trust = 0.65*saturate(1-6*difference(mapped,rgb));
        float3 value = lerp(raw,mapped,trust);
        rgb = lerp(value,rgb,saturate(5*(difference(ca,cb)-0.22)));
    }
