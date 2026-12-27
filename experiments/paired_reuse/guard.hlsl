#ifdef FX_REUSE_ZERO
    // A zero bidirectional field fixes all iterates to id, for both phases.
    [branch] if (all(atGrid(id) == 0)) {
        float3 left = imageA[id].rgb, right = imageB[id].rgb;
        [branch] if (all(left == right)) {
            outputImage[id] = float4(left, 1);
            mirroredImage[id] = float4(left, 1);
            return;
        }
        // Keep the original white stroke arithmetic (including its rounding).
        // At zero flow a colored stroke with delta <= .004 cannot also
        // have opposite-endpoint disagreement > .12 at this very pixel.
        [branch] if (!nearWhite(left, right)) {
            float3 ca = colorAt(id, false), cb = colorAt(id, true);
            float error = difference(ca, cb);
            float support = error < 1 ? 0.05 + 0.25 * saturate(4 * error) : 0;
            float3 a = lerp(ca, cb, support), b = lerp(cb, ca, support);
            outputImage[id] = float4(a * weights[30].z + b * weights[30].y, 1);
            mirroredImage[id] = float4(a * weights[0].y + b * weights[0].x, 1);
            return;
        }
    }
#endif
