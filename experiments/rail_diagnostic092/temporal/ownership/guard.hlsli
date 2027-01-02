// Does another local correspondence support keeping the current
// reconstruction? Project colors onto the direction from the new
// history sample to the original result.
float towardBase(float3 color,float3 proposed,float3 axis){
    return saturate(dot(color-proposed,axis));
}
float guardWeight(float2 left,float2 right,float2 prior,float3 l,float3 r,float3 base){
    float3 proposed=l*PHASE.y+r*PHASE.x;
    float3 change=base-proposed;
    float3 axis=change/max(.0004,dot(change,change));
    // Small corrections cannot erase a high-contrast contour.
    float risk=saturate((difference(proposed,base)-.025)*18);
    float2 u=normalize(prior);
    float evidence=0;
#if FX_INVALIDATION == 4
    // Allow the wrong background motion to be orthogonal to the fence.
    // Probe the same six positions as nearby plus the perpendicular axis.
    float a=0,b=0;
    [unroll]for(int direction=0;direction<2;direction++){
        float2 step=direction?float2(-u.y,u.x):u;
        [unroll]for(int i=1;i<=3;i++){
            float2 d=(2*i)*step;
            a=max(a,max(towardBase(colorAt(left+d,false),proposed,axis),
                        towardBase(colorAt(left-d,false),proposed,axis)));
            b=max(b,max(towardBase(colorAt(right+d,true),proposed,axis),
                        towardBase(colorAt(right-d,true),proposed,axis)));
        }
    }
    evidence=min(a,b);
#if HISTORY_MODE == 4
    // Protect lower-contrast edits too if the original color is
    // supported on both sides of the interval.
    risk=1;
#endif
#elif HISTORY_MODE == 3
    // Allow a local position error in either direction, independently
    // in A and B. Require a plausible alternative in both neighborhoods.
    float a=0,b=0;
    [unroll]for(int i=1;i<=3;i++){
        float2 d=(2*i)*u;
        a=max(a,max(towardBase(colorAt(left+d,false),proposed,axis),
                    towardBase(colorAt(left-d,false),proposed,axis)));
        b=max(b,max(towardBase(colorAt(right+d,true),proposed,axis),
                    towardBase(colorAt(right-d,true),proposed,axis)));
    }
    evidence=min(a,b);
#else
    // Tie the alternatives to the same output point. A displacement
    // increment d moves the A/B samples in opposite directions.
    [unroll]for(int k=-3;k<=3;k++){
        if(k==0)continue;
        float2 d=k*4*u;
        float a=towardBase(colorAt(left-PHASE.x*d,false),proposed,axis);
        float b=towardBase(colorAt(right+PHASE.y*d,true),proposed,axis);
        evidence=max(evidence,min(a,b));
    }
#endif
    return 1-risk*saturate(2*evidence-.4);
}
