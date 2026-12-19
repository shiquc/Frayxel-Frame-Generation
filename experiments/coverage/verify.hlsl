#if !defined(FX_FLOW_COARSE) && !defined(FX_SPARSE_GRID)
    // On a single level, recover an unambiguous interior motion when
    // the wider patch includes other layers. Avoid replacing good fits.
    if (!coarsest && longEdge > 200 && longEdge <= 400 && cost > 0.6) {
        float2 uv = (p + 0.5) / size;
        float2 ref = luma.SampleLevel(linearClamp, uv, 0);
        float src = reverse ? ref.y : ref.x;
        float2 fit = luma.SampleLevel(linearClamp, uv + best / size, 0);
        if (abs(src - (reverse ? fit.x : fit.y)) > 0.025 && abs(ref.x - ref.y) > 0.04) {
            float2 candidate = 0;
            int count = 0;
            [loop] for (int k = 0; k < 4; ++k) {
                float2 axis = k < 2 ? float2(1, 0) : float2(0, 1);
                [loop] for (int i = 2; i <= 16; ++i) {
                    float2 d = axis * ((k & 1) ? -2*i : 2*i);
                    float2 dst = luma.SampleLevel(linearClamp, uv + d / size, 0);
                    if (abs(src - (reverse ? dst.x : dst.y)) < 0.002) {
                        float error = 0, contrast = 0;
                        [unroll] for (int n = 0; n < 4; ++n) {
                            float2 q = p + 0.5 + float2((n&1) ? 1 : -1, (n&2) ? 1 : -1);
                            float2 a = luma.SampleLevel(linearClamp, q / size, 0);
                            float2 b = luma.SampleLevel(linearClamp, (q+d) / size, 0);
                            error += abs(reverse ? a.y-b.x : a.x-b.y);
                            contrast += abs(src - (reverse ? a.y : a.x));
                        }
                        if (error < 0.008 && contrast > 0.12) { candidate = d; count++; }
                    }
                }
            }
            if (count == 1) { best = candidate; cost = 0.05; }
        }
    }
#endif
