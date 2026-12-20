// A narrow feature may share its velocity with a larger nearby surface.
// Check a compact interior patch against unsmoothed coarse vectors. Do
// not change the original search if it already explains the interior.
#if defined(FX_FINE_GRID) && !defined(FX_PERFORMANCE)
    [branch] if (cost > 0.42) {
        float2 uv = (p + 0.5) / size;
        float2 ref = luma.SampleLevel(linearClamp, uv, 0);
        float2 fit = luma.SampleLevel(linearClamp, uv + best / size, 0);
        float src = reverse ? ref.y : ref.x;
        float miss = abs(src - (reverse ? fit.x : fit.y));
        [branch] if (miss > 0.045) {
            float2 cell = floor((p + 0.5) / 8);
            float score = 0.050;
            [loop] for (int k = 0; k < 8; ++k) {
                float2 axis = (k & 2) ? float2(0, 1) : float2(1, 0);
                float radius = k < 4 ? 2 : 8;
                float2 gridPos = cell + axis * ((k & 1) ? radius : -radius);
                float4 coarse = atGrid(4 * gridPos + 1.5);
                float2 d = 2 * (reverse ? coarse.zw : coarse.xy);
                float2 q = p + d;
                if (any(q < 1) || any(q > float2(size) - 2) || dot(d-best,d-best) < 9) continue;
                float2 end = luma.SampleLevel(linearClamp, (q + 0.5) / size, 0);
                float err = abs(src - (reverse ? end.x : end.y));
                [branch] if (err < 0.012) {
                    [unroll] for (int j = 0; j < 4; ++j) {
                        float2 offset = float2((j&1) ? 1 : -1, (j&2) ? 1 : -1);
                        float2 a = luma.SampleLevel(linearClamp, (p + offset + 0.5) / size, 0);
                        float2 b = luma.SampleLevel(linearClamp, (q + offset + 0.5) / size, 0);
                        err += abs(reverse ? a.y-b.x : a.x-b.y);
                    }
                    if (err < score) { best = d; score = err; }
                }
            }
        }
    }
#endif
