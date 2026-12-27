// Compare the two projected patches at the same support points.
// A mismatched central stripe is easily diluted by a large flat surround.
float2 localFix(float2 p, bool reverse, float2 best, float cost, float spacing, float yaw) {
    if (yaw==0) return best;
    float t=reverse ? -yaw : yaw;
    float2 middle=0.5*size-0.5;
    float2 ray=(p-middle)/size.x;
    float2 pred=(projectRay(ray,t)-ray)*size.x;
    if (length(pred-best)<2 || any(p+pred<2) || any(p+pred>=size-2)) return best;
    // Jacobian of projected patch at the cell, to account for stretching near the sides.
    float k=1/(1-ray.x*t/focal);
    float2 ux=float2((1+t*t)*k*k,ray.y*sqrt(1+t*t)*t/focal*k*k);
    float2 uy=float2(0,sqrt(1+t*t)*k);
    float2 p0=p+0.5;
    float src[9];
    float before=0, center=0;
    float scale=max(size.x,size.y)>200 ? 2.75 : 1.75;
    [unroll] for(int q=0;q<9;q++){
        float2 d=float2(q%3-1,q/3-1)*scale;
        float2 a=luma.SampleLevel(linearClamp,(p0+d)/size,0);
        float2 b=luma.SampleLevel(linearClamp,(p0+d+best)/size,0);
        src[q]=reverse ? a.y : a.x;
        float err=abs(src[q]-(reverse ? b.x : b.y));
        before+=err;
        if(q==4) center=err;
    }
    if(before<0.14 || (center<0.012 && before<0.4)) return best;
    float2 anchor=round(pred);
    float limit=before*0.70-0.03;
    float2 replacement=best;
    [loop] for(int i=0;i<15;i++){
        float2 d=anchor+float2(i%5-2,i/5-1);
        float score=0.012*length(d-pred);
        float mid=0;
        [unroll] for(int j=0;j<9;j++){
            float2 offset=((j%3-1)*ux+(j/3-1)*uy)*scale;
            float2 sampleB=luma.SampleLevel(linearClamp,(p0+d+offset)/size,0);
            float err=abs(src[j]-(reverse ? sampleB.x : sampleB.y));
            score+=err;
            if(j==4) mid=err;
        }
        if(score<limit && mid<center+0.025) {
            replacement=d;
            limit=score;
        }
    }
    return replacement;
}
