// Compare symmetric views of the same ray. No motion grid is needed for the fit.
groupshared uint yawBest;
groupshared float yawZero;
static const float focal = 0.43;

float2 projectRay(float2 xy, float t) {
    return float2(xy.x + focal*t, xy.y*sqrt(1+t*t)) / max(0.1,1-xy.x*t/focal);
}

// Repeat this small reduction per tile so no extra pass or resource is needed.
float fitYaw(uint lane) {
    if (lane==0) yawBest=0xffffffffu;
    GroupMemoryBarrierWithGroupSync();
    int step=int(lane)-31;
    float t=step/(240.0*focal);
    float aspect=float(size.y)/size.x;
    float score=0;
    [loop] for (int j=0;j<6;++j) {
#ifdef BAND
        [loop] for (int i=0;i<16;++i) {
            float2 ray=float2((i-7.5)*0.055,(j-2.5)*0.085*aspect);
#else
        [loop] for (int i=0;i<10;++i) {
            float2 ray=float2((i-4.5)*0.06,(j-2.5)*0.113*aspect);
#endif
            float2 a=projectRay(ray,-t)*float2(1,1/aspect)+0.5;
            float2 b=projectRay(ray, t)*float2(1,1/aspect)+0.5;
            float d=abs(luma.SampleLevel(linearClamp,a,0).x-luma.SampleLevel(linearClamp,b,0).y);
#ifdef BAND
            if (min(a.x,b.x)<0 || max(a.x,b.x)>1) d=0.035;
#endif
            score+=min(d,0.125);
        }
    }
    if (step==0) yawZero=score;
    if (lane<63) InterlockedMin(yawBest,(uint(score*1000000)<<6)|lane);
    GroupMemoryBarrierWithGroupSync();
    int winner=int(yawBest&63)-31;
    float best=(yawBest>>6)*0.000001;
    if (abs(winner)<5 || best+0.08>yawZero*0.80) return 0;
    float halfT=winner/(240.0*focal);
    return 2*halfT/(1-halfT*halfT);
}

float2 checkYaw(float2 p, bool reverse, float2 best, float cost, float spacing, float yaw) {
    if (yaw==0) return best;
    float2 ray=(p+0.5-0.5*size)/size.x;
    float2 shift=(projectRay(ray,reverse?-yaw:yaw)-ray)*size.x;
    if (any(p+shift<0) || any(p+shift>=size) || length(best-shift)<1.5) return best;
    float2 anchor=round(shift);
#ifdef VERIFY
    float raw=patchCost(p,best,reverse,spacing);
#ifdef STRONG
    float limit=raw*0.66-0.06;
#else
    float limit=raw*0.85-0.025;
#endif
#elif defined(LOOSE)
    float limit=cost+0.08;
#else
    float limit=cost*0.92-0.04;
#endif
    [loop] for (int x=-2;x<=2;++x) {
        [loop] for (int y=-1;y<=1;++y) {
            float2 d=anchor+float2(x,y);
            float trial=patchCost(p,d,reverse,spacing)+0.035*length(d-shift);
            if (trial<limit) {
                best=d;
                limit=trial;
            }
        }
    }
    return best;
}
