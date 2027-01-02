// The grid contains P->A, A->P for equal frame intervals.
// The spatial control uses the current A->B instead of negating A->P.
Texture2D<float4> previousGrid : register(t6);
#if defined(FX_TRACK_ENDPOINTS) && HISTORY_MODE == 2
RWTexture2D<float4> endpoints : register(u7);
#endif
float4 previousAt(float2 p){
    uint w,h;
    previousGrid.GetDimensions(w,h);
    return previousGrid.SampleLevel(linearClamp,(p+.5)/(4*float2(w,h)),0);
}
float2 prediction(float2 p){
#if HISTORY_MODE == 1
    return motion(p,false);
#else
    return -previousAt(p).zw;
#endif
}
#if defined(FX_INVALIDATION) && HISTORY_MODE >= 3
#include "invalidation/gates.hlsli"
#if FX_INVALIDATION >= 3
#include "ownership/guard.hlsli"
#endif
#endif
float3 withHistory(float2 p,float3 base,Candidate a,Candidate b,float2 residual,float miss){
    float delta=a.f1.z;
    if(delta<=.012 || miss<.125 || a.f1.y+max(residual.x,residual.y)<.023)return base;
    float2 v=prediction(p);
    if(length(v)>96)return base;
    float2 q=p-v*PHASE.x;
    if(outside(q))return base;
    float2 prior=prediction(q);
    float speed=length(prior);
    if(speed<.75 || speed>96)return base;
    float2 left=p-PHASE.x*prior,right=p+PHASE.y*prior;
    if(any(min(left,right)<1.5)||any(max(left,right)>float2(size)-2.5))return base;
    float2 current=motion(left,false);
    float2 back=-motion(right,true);
    float fit=min(length(prior-current),length(prior-back));
    float3 l=colorAt(left,false),r=colorAt(right,true);
    float cost=difference(l,r);
    float err=min(residual.x,residual.y)+.45*a.f1.y;
    if(cost>.16 || err<=cost+.005)return base;
#if defined(FX_TRACK_ENDPOINTS) && HISTORY_MODE == 2
    uint slot=(uint)floor(6*PHASE.x+.5)-1;
    endpoints[uint2(p)+uint2(0,slot*size.y)]=float4(left,right);
#endif
    float weight=saturate((err-cost-.005)*10)*saturate(1.15-6*cost)
                *saturate((delta-.012)*14)*saturate(5*min(PHASE.x,PHASE.y));
#if defined(FX_INVALIDATION) && HISTORY_MODE >= 3
    weight*=localTrust(q,left,right,prior,current,back,cost,l,r,base);
#if FX_INVALIDATION >= 3
    weight*=guardWeight(left,right,prior,l,r,base);
#endif
#elif HISTORY_MODE >= 3
    // P -> A must corroborate A -> P. Disallow reversals, disocclusions
    // with no previous source and large inconsistencies with both current flows.
    float2 old=left-prior;
    if(outside(old))return base;
    float cycle=length(previousAt(old).xy-prior);
    float bound=1.25+.09*speed;
    if(cycle>bound || fit>2*bound || dot(current+back,prior)<=0)return base;
    weight*=saturate(1.5-cycle/bound)*saturate(1.5-.6*fit/bound);
#if HISTORY_MODE == 4
    float sideError=0;
    [unroll]for(int axis=0;axis<2;axis++){
        float2 s=axis?float2(0,1.5):float2(1.5,0);
        float e0=difference(colorAt(left-s,false),colorAt(right-s,true));
        float e1=difference(colorAt(left+s,false),colorAt(right+s,true));
        sideError+=min(e0,e1)+.25*max(e0,e1);
    }
    weight*=saturate(1.2-4*sideError)*saturate(1.5-length(v-prior)/bound);
#endif
#endif
    float3 proposed=l*PHASE.y+r*PHASE.x;
#ifdef FX_INVALIDATION
    float cap=.055;
#else
    float cap=HISTORY_MODE==4?.027:.055;
#endif
    return lerp(base,proposed,weight*min(.75,cap/max(.001,difference(base,proposed))));
}
