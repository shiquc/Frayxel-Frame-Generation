// Require an isolated intensity peak or trough relative to both warps.
// More variation at the fixed location requires proportionally more contrast.
// A moving pattern can still line up at both endpoints. Reject it when either
// full displacement explains the pixel. No extra textures or history.
    float level = 0.5 * (left.g + right.g);
    float side = level - clamp(level, min(a.rgb.g,b.rgb.g), max(a.rgb.g,b.rgb.g));
    [branch] if (a.f1.z < 0.08 && abs(side) > max(0.15, 4.0*a.f1.z)) {
        float4 v = atGrid(p);
        float x = colorAt(p + v.xy,true).g, y = colorAt(p + v.zw,false).g;
        float projected = level - clamp(level,min(x,y),max(x,y));
        if (side * projected > 0.05 && abs(projected) > 0.15)
            a.rgb = b.rgb = raw;
    }
