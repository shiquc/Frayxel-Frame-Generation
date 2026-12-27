// Both endpoints must support a narrow ridge across at least one diagonal.
// Opposite corners also cover the intersection of two thin axial strokes.
    float ink = min(left.g, right.g);
    [branch] if (ink > 0.42 && a.f1.z < 0.075 && ink > min(a.rgb.g, b.rgb.g) + 0.10) {
        int2 q = int2(p);
        float4 edge;
        [unroll] for (int i = 0; i < 4; ++i) {
            int2 r = q + int2(i & 1 ? 2 : -2, i & 2 ? 2 : -2);
            edge[i] = max(imageA[r].g, imageB[r].g);
        }
        if (min(max(edge.x,edge.w), max(edge.y,edge.z)) < ink - 0.17 &&
            all(p >= 2) && all(p + 2 < size))
            a.rgb = b.rgb = raw;
    }
