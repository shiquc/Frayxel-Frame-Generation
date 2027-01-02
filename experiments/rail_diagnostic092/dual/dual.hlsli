Texture2D<float4> profiles : register(t6);
float4 profileAt(float2 p) {
    return profiles.Load(int3(clamp(int2(floor(p/16)),0,int2((size-1)/16)),0));
}
float3 layerSample(float2 p,float3 rgb,float2 residual,float delta,float split,float miss) {
    if(any(size<192) || all(min(p,float2(size)-1-p)>=80))return rgb;
    float4 m=profileAt(p);
    float dx=m.y>=m.w?m.x:m.z;
    float trust=max(m.y,m.w);
    if(trust<=.04 || abs(dx)<1 || delta<.005)return rgb;
    float2 offset=float2(dx,0);
    float2 a=p-PHASE.x*offset,b=p+PHASE.y*offset;
    if(outside(a)||outside(b))return rgb;
    float3 l=colorAt(a,false),r=colorAt(b,true);
    float err=difference(l,r);
    float3 alt=l*PHASE.y+r*PHASE.x;
    float amount=trust*saturate(1-6*err)*saturate(8*min(PHASE.x,PHASE.y));
#if DUAL_MODE >= 2
    // Test the same motion at both predicted source locations. The reverse
    // motion has already been converted to forward displacement by the profile pass.
    float2 left=profileAt(a).xy,right=profileAt(b).zw;
    float roundTrip=saturate(1-abs(left.x-right.x)*.60)*min(left.y,right.y);
    float away=max(abs(left.x-dx),abs(right.x-dx));
    amount*=saturate(roundTrip*2)*saturate(1.5-away);
    if(amount<.01 || delta<.014)return rgb;
    float2 s=float2(1.5,0);
    if(outside(a-s)||outside(a+s)||outside(b-s)||outside(b+s))return rgb;
    float3 al=colorAt(a-s,false),ar=colorAt(a+s,false);
    float3 bl=colorAt(b-s,true),br=colorAt(b+s,true);
    float stroke=min(max(difference(l,al),difference(l,ar)),max(difference(r,bl),difference(r,br)));
    float sides=.5*(difference(al,bl)+difference(ar,br));
    float agreement=saturate(1.2-3.0*sides);
    float foreground=saturate((stroke-.025)*8);
    float evidence=saturate((split+min(residual.x,residual.y)-err-.012)*8);
    amount*=agreement*max(foreground,evidence);
#endif
#if DUAL_MODE >= 3
    // Keep the background prediction in ambiguous regions and bound colour jumps.
    amount*=saturate((min(residual.x,residual.y)+split-err-.015)*9)
           *saturate((delta-.02)*12)*saturate(1.25-3*err);
    amount*=min(.75,.055/max(.001,difference(rgb,alt)));
#endif
    return lerp(rgb,alt,amount);
}
