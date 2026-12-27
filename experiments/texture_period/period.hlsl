// One score per motion grid point and input, shared by every candidate.
// Compare short translations of the source patch to itself along each axis.
static float2 detailWeight;

float2 axisRepeat(int2 origin, int2 dir, out float2 variation, out float2 detail) {
    float2 y[9];
    detail=0;
    [unroll] for(int i=0; i<9; ++i) {
        int2 at=clamp(origin+dir*(i-4),int2(0,0),int2(size)-1);
        float4 s=combined.Load(int3(at,0));
        y[i]=s.xy;
        detail+=s.zw;
    }
    variation=0;
    [unroll] for(int j=1; j<9; ++j) variation+=abs(y[j]-y[j-1]);
    variation*=0.125;
    detail*=1.0/9.0;
    float2 least=1;
    [unroll] for(int lag=2;lag<=4;++lag) {
        float2 diff=0;
        [unroll] for(int k=0;k<9-lag;++k) diff+=abs(y[k]-y[k+lag]);
        least=min(least,diff/(9-lag));
    }
    // A flat line alone is not evidence of a repeating pattern.
    return saturate((0.85*variation-least)/(0.5*variation+0.006));
}

float2 localWeight(float2 p) {
    float2 vx,vy,dx,dy;
    float2 rx=axisRepeat(int2(p),int2(1,0),vx,dx);
    float2 ry=axisRepeat(int2(p),int2(0,1),vy,dy);
    // High subpixel contrast with almost no remaining spatial variation
    // is also ambiguous after downsampling.
    float2 distinguish=saturate((vx+vy)/(0.24*(dx+dy)+0.004));
    return (1-max(rx,ry))*distinguish;
}
