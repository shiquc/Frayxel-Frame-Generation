// A stable neighbour with the same ink supports antialiased edges.
// Read neighbours only for bright, saturated and nearly unchanged pixels.
bool inkAt(int2 q, float3 ink) {
    if (any(q < 0) || any(q >= int2(size))) return false;
    float3 a = imageA[q].rgb, b = imageB[q].rgb;
    return difference(a,b) <= 0.004 && difference(ink, 0.5 * (a+b)) < 0.22;
}

bool colorStroke(int2 p, float3 a, float3 b, float delta) {
    float3 ink = (a+b) * 0.5;
    float hi = max(ink.r, max(ink.g, ink.b));
    float lo = min(ink.r, min(ink.g, ink.b));
    [branch] if (delta <= 0.08 && hi >= 0.75 && hi-lo >= 0.45) {
        return inkAt(p + int2(1,0), ink) || inkAt(p - int2(1,0), ink) ||
               inkAt(p + int2(0,1), ink) || inkAt(p - int2(0,1), ink);
    }
    return false;
}
