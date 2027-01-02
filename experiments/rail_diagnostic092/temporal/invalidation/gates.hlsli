// Both vectors start in A. A->P and A->B pointing the same way
// with comparable lengths are evidence of a change of direction.
bool turnedAt(float2 at,float2 toPast){
    float2 future=motion(at,false);
    float shorter=min(length(toPast),length(future));
    return shorter>.45 && length(future-toPast)<.7*shorter+.45;
}
float evidence(float2 left,float2 right,float2 offset){
    return difference(colorAt(left+offset,false),colorAt(right+offset,true));
}
// A sample on a moving contour should have similar signed color
// changes in both frames. Constant patches cannot supply this evidence.
float sharedEdge(float3 a,float3 b){
    float3 overlap=max(0,min(abs(a),abs(b))-.5*abs(a-b));
    return max(overlap.x,max(overlap.y,overlap.z));
}
float localTrust(float2 q,float2 left,float2 right,float2 prior,float2 current,float2 back,float cost,
                 float3 l,float3 r,float3 base){
    if(turnedAt(q,-prior) || turnedAt(left,previousAt(left).zw))return 0;
#if HISTORY_MODE == 4 || FX_INVALIDATION >= 2
    // A mixed cell is not automatically invalid. Check whether the
    // motion has support on either side at the two current endpoints.
    float tol=1.5+.12*length(prior);
    float conflict=length(current-back);
    float drift=length(previousAt(left).zw+prior);
    float risk=saturate(max(conflict,drift)/tol-.5);
    float2 u=normalize(prior)*2;
    float worst=max(evidence(left,right,u),evidence(left,right,-u));
    float mismatch=saturate(10*(worst-cost-.035));
    float trust=(1-risk*mismatch)*saturate(1.75-drift/(2*tol));
#if FX_INVALIDATION == 2
    float plus=sharedEdge(colorAt(left+u,false)-l,colorAt(right+u,true)-r);
    float minus=sharedEdge(colorAt(left-u,false)-l,colorAt(right-u,true)-r);
    float change=difference(base,l*PHASE.y+r*PHASE.x);
#if HISTORY_MODE == 3
    // One supported transition may be a silhouette.
    trust*=saturate(max(plus,minus)/(.02+.65*change));
#else
    // Favor narrow lines with texture on both sides.
    trust*=saturate((min(plus,minus)+.25*max(plus,minus))/(.02+.65*change));
#endif
#endif
    return trust;
#else
    return 1;
#endif
}
