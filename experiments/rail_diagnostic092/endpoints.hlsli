// Private two-input experiment. Coordinates p/v are in quarter-scale pixels.
// Keep away from unobserved samples. The return test uses the unranked motion grid.
Texture2D<float4> firstImage : register(t6);
Texture2D<float4> lastImage : register(t7);
float patchCost(float2 p, float2 v, bool rev, float2 size) {
    float2 q = p + v;
    if (any(min(q,size-q) < 5)) return 2;
    float total = 0;
    [loop] for(int j=-4;j<=4;j+=2) {
        [loop] for(int i=-4;i<=4;i+=2) {
            float2 start=(p+float2(i,j))/size, end=(q+float2(i,j))/size;
            float3 a=firstImage.SampleLevel(bil,rev?end:start,0).rgb;
            float3 b=lastImage.SampleLevel(bil,rev?start:end,0).rgb;
            total+=dot(abs(a-b),float3(.25,.5,.25));
        }
    }
    return total/25;
}
float2 compareEndpoints(float2 winner,float2 props[9],float2 p,bool rev) {
    float2 size=dims(firstImage);
    float2 edge=min(p*4,size-p*4);
    if(min(edge.x,edge.y)>96 || min(edge.x,edge.y)<5) return winner;
    float initial=patchCost(p*4,winner*4,rev,size);
    if(initial>1 || initial<.012) return winner;
    float best=initial;
    float2 alt=winner;
    [loop] for(int i=0;i<9;i++) {
        float2 v=props[i];
        if(length(v-winner)<.15 || (i>0 && length(v-props[0])<.15)) continue;
        float value=patchCost(p*4,v*4,rev,size);
        if(value<best){
            alt=v;
            best=value;
        }
    }
#ifdef VERIFY_RETURN
    if(best>.65*initial || initial-best<.01) return winner;
    float2 q=(p+alt)*.25;
    float cycle=min(length(alt+side(lin(field,q),!rev)),length(alt+side(pick(field,q),!rev)));
    if(cycle>.55+.06*length(alt)) return winner;
#endif
    return alt;
}
