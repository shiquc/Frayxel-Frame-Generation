// Only on the 1/32 grid. t3 supplies the existing 1/8 two-channel luminance.
float detailMatch(float2 p, float2 move, bool reverse) {
    uint w,h;
    vectors.GetDimensions(w,h);
    float2 scale = 1.0 / float2(w,h);
    float best = 1e6;
    [loop] for (int y = -2; y <= 2; ++y) {
        [loop] for (int x = -2; x <= 2; ++x) {
            float2 delta = move*4 + float2(x,y);
            float2 total = 0;
            [unroll] for (int i = 0; i < 9; ++i) {
                float2 offset = float2(i%3-1,i/3-1);
                float2 pos = (p+0.5)*4 + offset*float2(5.5,6.5);
                float2 a = vectors.SampleLevel(linearClamp,pos*scale,0).xy;
                float2 b = vectors.SampleLevel(linearClamp,(pos+delta)*scale,0).xy;
                total += abs(a-b.yx);
            }
            best = min(best,reverse ? total.y : total.x);
        }
    }
    return best;
}

bool keepLong(float2 p, float2 original, float2 shorter, bool reverse) {
    float a = detailMatch(p, original, reverse);
    float b = detailMatch(p, shorter, reverse);
    return a + 0.01 < b * 0.8;
}
