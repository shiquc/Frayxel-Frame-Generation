// Test only changed predictions. Both light and dark narrow details qualify.
    float ink = (left.g + right.g) * 0.5;
    [branch] if (a.f1.z < 0.06 && abs(ink - (a.rgb.g+b.rgb.g)*0.5) > 0.09) {
        float4 edge;
        [unroll] for (int i = 0; i < 4; ++i) {
            int2 r = int2(p) + int2(i & 1 ? 2 : -2, i & 2 ? 2 : -2);
            float x = imageA[r].g, y = imageB[r].g;
            edge[i] = ink - clamp(ink, min(x,y), max(x,y));
        }
        float2 across = min(abs(edge.xy), abs(edge.wz));
        if (any((across > 0.16) & (edge.xy * edge.wz > 0)) &&
            all(p >= 2) && all(p + 2 < size))
            a.rgb = b.rgb = raw;
    }
