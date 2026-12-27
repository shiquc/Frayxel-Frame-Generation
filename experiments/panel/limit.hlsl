// Preserve the motion prediction within the observed component range.
// The tighter interval on stationary strokes keeps the border in place.
    [branch] if (panelMask[id/32]) {
        float3 ca = imageA[id].rgb, cb = imageB[id].rgb;
        float3 pad = 0.014 + 0.08 * abs(ca-cb);
        rgb = clamp(rgb, min(ca,cb)-pad, max(ca,cb)+pad);
    }
