#ifdef FX_REUSE_ZERO
    // A zero bidirectional field at this pixel fixes every iterative lookup.
    // Both residuals are equal, the separation and fallback are zero.
    [branch] if (all(atGrid(id) == 0)) {
        float3 left = imageA[id].rgb, right = imageB[id].rgb;
        float3 a = left, b = right;
        [branch] if (any(left != right)) {
            // Preserve filtered source samples and the saturated-error convention.
            float3 ca = colorAt(id, false), cb = colorAt(id, true);
            float error = difference(ca, cb);
            float support = error < 1 ? 0.05 + 0.25 * saturate(4 * error) : 0;
            a = lerp(ca, cb, support);
            b = lerp(cb, ca, support);
            bool protect = colorStroke(id, left, right, difference(left, right));
            [branch] if (nearWhite(left, right)) {
                int2 q = int2(id);
                protect = protect || stableWhite(q + int2(1,0)) || stableWhite(q - int2(1,0)) ||
                          stableWhite(q + int2(0,1)) || stableWhite(q - int2(0,1));
            }
            [branch] if (protect) {
                float3 r0 = left * weights[30].z + right * weights[30].y;
                float3 r1 = left * weights[0].y + right * weights[0].x;
                outputImage[id] = float4(r0 * weights[30].z + r0 * weights[30].y, 1);
                mirroredImage[id] = float4(r1 * weights[0].y + r1 * weights[0].x, 1);
                return;
            }
        }
        outputImage[id] = float4(a * weights[30].z + b * weights[30].y, 1);
        mirroredImage[id] = float4(a * weights[0].y + b * weights[0].x, 1);
        return;
    }
#endif
