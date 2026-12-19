#if !defined(FX_FLOW_COARSE) && !defined(FX_SPARSE_GRID)
    // Seed a second velocity using a small interior patch on one pyramid level.
    if (!coarsest && longEdge > 200 && longEdge <= 400 && cost > 0.6) {
        float2 uv = (p + 0.5) / size;
        float2 ref = luma.SampleLevel(linearClamp, uv, 0);
        float src = reverse ? ref.y : ref.x;
        float minimum = 0.05;
        [loop] for (int k = 0; k < 4; ++k) {
            float2 axis = k < 2 ? float2(1, 0) : float2(0, 1);
            [loop] for (int i = 2; i <= 16; ++i) {
                float2 d = axis * ((k & 1) ? -2*i : 2*i);
                float2 dst = luma.SampleLevel(linearClamp, uv + d / size, 0);
                if (abs(src - (reverse ? dst.x : dst.y)) < 0.01) {
                    float error = 0;
                    [unroll] for (int n = 0; n < 4; ++n) {
                        float2 q = p + 0.5 + float2((n&1) ? 1 : -1, (n&2) ? 1 : -1);
                        float2 a = luma.SampleLevel(linearClamp, q / size, 0);
                        float2 b = luma.SampleLevel(linearClamp, (q+d) / size, 0);
                        error += abs(reverse ? a.y-b.x : a.x-b.y);
                    }
                    if (error < minimum) { minimum = error; best = d; cost = error * 6.25; }
                }
            }
        }
    }
#endif
