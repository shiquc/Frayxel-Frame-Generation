// Restrict to strokes that stand out in the same direction against
// both motion predictions. Verify against opposing endpoint projections.
    float lo = min(left.g,right.g), hi = max(left.g,right.g);
    float down = lo - max(a.rgb.g,b.rgb.g);
    float up = min(a.rgb.g,b.rgb.g) - hi;
    [branch] if (a.f1.z < 0.085 && max(down,up) > 0.08) {
        float4 v = atGrid(p);
        float x = colorAt(p + v.xy,true).g, y = colorAt(p + v.zw,false).g;
        if ((down > 0 && lo - max(x,y) > 0.14) ||
            (up > 0 && min(x,y) - hi > 0.14))
            a.rgb = b.rgb = raw;
    }
