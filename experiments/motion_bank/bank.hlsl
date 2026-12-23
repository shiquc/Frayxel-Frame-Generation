// One alternate in each direction, stored separately from the shipping field.
#ifdef FX_FINE_GRID
RWTexture2D<float4> bankOut : register(u4);

float4 cornerErrors(float2 p, float2 d, bool rev) {
    float4 e;
    [unroll] for (int k = 0; k < 4; ++k) {
        float2 q = p + 0.5 + float2((k & 1) ? 1.5 : -1.5, (k & 2) ? 1.5 : -1.5);
        float2 a = luma.SampleLevel(linearClamp, q / size, 0);
        float2 b = luma.SampleLevel(linearClamp, (q+d) / size, 0);
        e[k] = rev ? abs(a.y-b.x) : abs(a.x-b.y);
    }
    return e;
}

float2 minority(float2 p, float2 chosen, float2 opposite, bool rev) {
    float4 primary = cornerErrors(p, chosen, rev);
    float2 saved = chosen;
    float best = 0.004;
    float2 grid = (p+0.5)/8 - 0.5;
    [loop] for (int k = 0; k < 6; ++k) {
        float2 d = 0;
        if (k < 4) {
            float2 cell = floor(grid) + float2(k & 1, k >> 1);
            float4 pair = 2 * atGrid(4*(cell+0.5)-0.5);
            d = rev ? pair.zw : pair.xy;
        } else if (k == 4) d = -opposite;
        if (length(d-chosen) < 3 || any(p+d < 0) || any(p+d >= size)) continue;
        float4 err = cornerErrors(p, d, rev);
        // Reward a coherent pair of corners even if the other side belongs
        // to the dominant layer. A good match on just one point is unsafe.
        float4 gain = min(primary, 0.25) - 1.25 * err;
        float4 pairs = min(gain, gain.yxwz);
        float2 sides = min(gain.xy, gain.zw);
        float score = max(max(pairs.x,pairs.z), max(sides.x,sides.y));
        if (score > best) {
            saved = d;
            best = score;
        }
    }
    return saved;
}
#endif
