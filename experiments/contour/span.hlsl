    // A line can remain stationary even when the contrast across it changes.
    // Compare both sides of each axis, avoiding any assumptions about panel location.
    float drift = abs(rgb.g - raw.g);
    [branch] if (a.f1.z < 0.080 && drift > 0.046 + a.f1.z) {
        float4 mv = atGrid(id);
        float2 projection = float2(colorAt(id + mv.xy, true).g,
                                   colorAt(id + mv.zw, false).g) - raw.g;
        float harder = max(abs(projection.x), abs(projection.y));
        [branch] if (harder > 0.075 + a.f1.z) {
            int2 c = int2(id);
            float2 center = float2(imageA[c].g, imageB[c].g);
            float2 across = 0, along = 0;
            float strong = 0;
            [unroll] for (int i = 0; i < 4; ++i) {
                int2 d = i == 0 ? int2(3,0) : i == 1 ? int2(-3,0) :
                         i == 2 ? int2(0,3) : int2(0,-3);
                int2 q = clamp(c+d, 0, int2(size)-1);
                float2 grad = center - float2(imageA[q].g, imageB[q].g);
                float stepSize = max(abs(grad.x), abs(grad.y));
                float common = max(min(grad.x, grad.y), min(-grad.x, -grad.y));
                strong = max(strong, common - 0.65 * abs(grad.x - grad.y));
                float score = max(common, 0.55 * stepSize);
                if (i < 2) {
                    across.x = max(across.x, score);
                    along.x = max(along.x, stepSize);
                } else {
                    across.y = max(across.y, score);
                    along.y = max(along.y, stepSize);
                }
            }
            float2 lineScore = saturate((0.083 - along) * 22) * saturate((across.yx - 0.042) * 18);
            float trust = max(lineScore.x, lineScore.y);
#ifdef KEEP_STROKES
            // Off-axis strokes require corroboration by both directions of motion.
            float side = min(abs(projection.x), abs(projection.y));
            float stroke = saturate((strong - 0.085) * 10) * saturate((side - 0.060 - a.f1.z) * 14);
            trust = max(trust, stroke);
#endif
            rgb = lerp(rgb, raw, trust * saturate((0.080 - a.f1.z) * 26));
        }
    }
