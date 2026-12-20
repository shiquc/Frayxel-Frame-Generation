// A scrolling pattern can have the same colour in both input frames.
// Keep motion when it also explains the colour at both projected endpoints.
bool colorStroke(int2 p, float3 a, float3 b, float delta) {
    [branch] if (delta <= 0.012) {
        float3 ink = (a+b) * 0.5;
        float hi = max(ink.r, max(ink.g, ink.b));
        float lo = min(ink.r, min(ink.g, ink.b));
        [branch] if (hi >= 0.78 && hi-lo >= 0.45) {
            float2 endA = p + motion(p, true);
            float2 endB = p + motion(p, false);
            float fwd = difference(a, colorAt(endB, true));
            float rev = difference(b, colorAt(endA, false));
            return max(fwd, rev) > 0.12;
        }
    }
    return false;
}
