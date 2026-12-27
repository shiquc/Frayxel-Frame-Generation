    // Only revisit visibly displaced colours with a stable screen-space centre.
    float drift = abs(rgb.g - raw.g);
    [branch] if (a.f1.z < 0.072 && drift > 0.055 + a.f1.z) {
        float4 mv = atGrid(id);
        float forward = colorAt(id + mv.xy, true).g;
        float backward = colorAt(id + mv.zw, false).g;
        // An aligned period of a moving texture is not a fixed contour.
        float missBoth = min(abs(forward - raw.g), abs(backward - raw.g));
        [branch] if (missBoth > 0.055 + a.f1.z) {
            int2 c = int2(id);
            float2 center = float2(imageA[c].g, imageB[c].g);
            float2 strength = 0;
#ifdef VERIFY_EDGE
            float2 along = 0, peak = 0;
#endif
            [unroll] for (int i = 0; i < 4; ++i) {
                int2 d = i == 0 ? int2(2,0) : i == 1 ? int2(-2,0) :
                         i == 2 ? int2(0,2) : int2(0,-2);
                int2 q = clamp(c+d, 0, int2(size)-1);
                float2 gradient = center - float2(imageA[q].g, imageB[q].g);
                float sameSign = max(min(gradient.x, gradient.y), min(-gradient.x, -gradient.y));
                float support = sameSign - 0.6 * abs(gradient.x - gradient.y);
#ifdef VERIFY_EDGE
                // Track the largest contrast independently for a line with changing background.
                float stepSize = max(abs(gradient.x), abs(gradient.y));
                if (i < 2) along.x = max(along.x, stepSize);
                else along.y = max(along.y, stepSize);
                peak += i < 2 ? float2(stepSize,0) : float2(0,stepSize);
#endif
                if (i < 2) strength.x = max(strength.x, support);
                else strength.y = max(strength.y, support);
            }
            float edge = max(strength.x, strength.y);
            float trust = saturate((edge - 0.055) * 12) * saturate((0.072 - a.f1.z) * 30);
#ifdef VERIFY_EDGE
            // Never relax the two-projection veto. Reject a weak isolated texture match.
            float straight = max(saturate((0.05-along.x)*30)*saturate((peak.y-0.12)*8),
                                 saturate((0.05-along.y)*30)*saturate((peak.x-0.12)*8));
            float shape = saturate((edge - 0.11) * 9);
            trust = max(straight, shape) * saturate((0.055-a.f1.z)*34);
#endif
#ifdef REQUIRE_LINE
            // Follow the tangent on both sides. Leave isolated matches and corners alone.
            [branch] if (trust > 0) {
                int2 tangent = strength.x > strength.y ? int2(0,3) : int2(3,0);
                int2 u = clamp(c-tangent, 0, int2(size)-1);
                int2 v = clamp(c+tangent, 0, int2(size)-1);
                float2 deviation = max(abs(center - float2(imageA[u].g, imageB[u].g)),
                                       abs(center - float2(imageA[v].g, imageB[v].g)));
                trust *= saturate((0.085 - max(deviation.x, deviation.y)) * 20);
            }
#endif
            rgb = lerp(rgb, raw, trust);
        }
    }
