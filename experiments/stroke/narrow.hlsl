// Narrow features must stand apart from the background at opposite corners.
// Average two-by-two footprints to reduce sensitivity to individual texels.
// Projection agreement on either side rejects periodic motion.
    float level = (left.g + right.g) * 0.5;
    float side = level - clamp(level,min(a.rgb.g,b.rgb.g),max(a.rgb.g,b.rgb.g));
    [branch] if (a.f1.z < 0.085 && abs(side) > max(0.12, 3*a.f1.z)) {
        float4 v = atGrid(p);
        float x = colorAt(p + v.xy,true).g, y = colorAt(p + v.zw,false).g;
        float projected = level - clamp(level,min(x,y),max(x,y));
        [branch] if (projected * side > 0.034 && abs(projected) > 0.12) {
            float l = colorAt(float2(p) - 3.5,false).g;
            float h = colorAt(float2(p) + 3.5,true).g;
            float local = level - clamp(level,min(l,h),max(l,h));
            if (local * side > 0.018 && abs(local) > 0.085)
                a.rgb = b.rgb = raw;
        }
    }
