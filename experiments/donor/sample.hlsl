    // Inspect one displaced source only when the two warps disagree.
    // A bright stroke fixed at the donor location can be dragged into its neighbour.
    float gap = a.rgb.g - b.rgb.g;
    [branch] if (abs(gap) > 0.12) {
        bool first = gap > 0;
        float3 bright = first ? a.rgb : b.rgb;
        float3 other = first ? b.rgb : a.rgb;
        float2 q = first ? a.origin : b.origin;
        float2 dist = abs(q - p);
        float lo = min(bright.r, min(bright.g, bright.b));
        float hi = max(bright.r, max(bright.g, bright.b));
        bool candidate = max(dist.x, dist.y) > 1 && lo > 0.42 && hi - lo < 0.12 && !outside(q);
#ifdef CHECK_TARGET
        // Require both real endpoints to contradict the suspected bright sample.
        candidate = candidate && bright.g > max(left.g, right.g) + 0.10 &&
                    abs(left.g - right.g) < 0.09 && abs(other.g - (left.g + right.g) * 0.5) < 0.10;
#endif
        [branch] if (candidate) {
            float stable = difference(bright, colorAt(q, first));
            float reject = saturate(1 - 24 * stable) * saturate((abs(gap) - 0.12) * 8);
            float3 corrected = lerp(bright, other, reject);
            if (first) a.rgb = corrected;
            else b.rgb = corrected;
        }
    }
