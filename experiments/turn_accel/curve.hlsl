Texture2D<float2> lastTurn : register(t6);
void saveCurve(float measured, float yaw) {
    float prev=passValue ? lastTurn[uint2(0,0)].x : 1000;
    bool cut=imageA[uint2(0,0)].x!=0;
    if (cut) measured=1000;
    float curve=0;
    if (!cut && yaw!=0 && prev!=1000 &&
        (prev*measured>0 || (passValue==2 && prev==0))) {
        float ratio=prev/measured;
        if (ratio<=2 && abs(prev-measured)>=2)
            curve=0.5*(ratio-1);
    }
    nextLuma[uint2(0,0)]=float2(measured,curve);
}

float2 adjustTime(float2 phase) {
    float offset=weights[1].x*luma[uint2(0,0)].y*phase.x*phase.y;
    return phase+float2(offset,-offset);
}
