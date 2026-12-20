#if defined(FX_AUTO_CUT) && !defined(FX_FINE_GRID) && !defined(FX_FLOW_COARSE)
    // P -> A -> B with equal input intervals. A->P is already anchored on A.
    // For the reverse search project B back onto A using the current winner.
    [branch] if (passValue && !coarsest && cost > 0.5 && dot(best, best) >= 1.0) {
        float2 a = reverse ? p + best : p;
        int2 cell = int2(floor((a + 0.5) * 0.25));
        float2 back = history.Load(int3(cell, 0)).zw;
        float2 d = reverse ? back : -back;
        float2 q = a + back;
        float2 dst = p + d;
        float2 delta = d - best;
        // A cut leaves CUT_MOTION in all four channels. Exclude it before
        // any dependent read, together with stops, reversals and border exits.
        [branch] if (all(abs(d) < CUT_MOTION) && dot(d, best) > 0 &&
                     dot(d, prior) >= 0 && dot(delta, delta) >= 1 &&
                     all(a >= 0) && all(a < size) && all(q >= 0) && all(q < size) &&
                     all(dst >= 0) && all(dst < size)) {
            bool allow = true;
            [branch] if (passValue >= 2) {
                float2 cycle = back + history.Load(int3(int2(floor((q + 0.5) * 0.25)), 0)).xy;
                allow = dot(cycle, cycle) <= 2.25 && length(delta) <= 2 + 0.5 * length(best);
            }
            [branch] if (allow) {
                // Compare unpenalized photometric costs on this pair only.
                float current = patchCost(p, best, reverse, spacing);
                float limit = min(current * 0.8, current - 0.12);
                [loop] for (int k = 0; k < (passValue == 3 ? 5 : 1); ++k) {
                    float2 offset = k == 0 ? 0 : k <= 2 ? float2(k == 1 ? -1 : 1, 0)
                                                          : float2(0, k == 3 ? -1 : 1);
                    float2 trial = d + offset;
                    float error = patchCost(p, trial, reverse, spacing);
                    if (error < limit && dot(trial, best) > 0 && all(p + trial >= 0) &&
                        all(p + trial < size)) {
                        limit = error;
                        best = trial;
                    }
                }
            }
        }
    }
#endif
