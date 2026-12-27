// One source-space update of the inverse warp. The grid itself is untouched.
float2 edgeMotion(float2 p, bool rev, float2 hint) {
    float2 linearV = motion(p,rev);
    float2 uv = (p + 0.5) * 0.25;
    float2 nearV = motion(floor(uv)*4 + 1.5,rev);
    float jump = length(nearV-linearV);
#ifdef AGREE
    // Prefer a discrete vector when it agrees with the opposite prediction.
    float nearError = length(nearV-hint);
    float support = saturate((length(linearV-hint)-nearError-0.75)*0.5);
    return lerp(linearV,nearV,support*saturate(1.5-0.5*nearError));
#else
    [branch] if (jump < 0.75 || outside(p)) return linearV;
    float3 source = colorAt(p,rev);
#ifdef VERIFY
    if (outside(p+nearV) || outside(p+linearV)) return linearV;
    float e0 = difference(source,colorAt(p+linearV,!rev));
    float e1 = difference(source,colorAt(p+nearV,!rev));
    float support = saturate((e0-e1-0.035)*10)*saturate(1-5*e1);
    return lerp(linearV,nearV,support);
#else
    // Joint bilateral interpolation using the four grid centres.
    float2 f = frac(uv-0.5);
    float2 sum = 0;
    float denom = 0;
    [unroll] for(int j=0;j<4;++j) {
        float2 side = float2(j&1,j>>1);
        float2 at = (floor(uv-0.5)+side)*4+1.5;
        float2 w = 1-abs(f-side);
        float e = difference(source,colorAt(at,rev));
        float alpha = w.x*w.y / (1+196*e*e);
        sum += motion(at,rev)*alpha;
        denom += alpha;
    }
    return lerp(linearV,sum/max(denom,0.0001),saturate((jump-0.75)*0.8)*saturate(4*denom));
#endif
#endif
}
