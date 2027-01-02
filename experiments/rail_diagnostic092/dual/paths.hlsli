// Rescore two distinct trajectories from the existing full resolution field.
// The projected points are taken before colour repair. No extra motion pass.
float pairCost(float2 a,float2 b,float3 ca,float3 cb) {
    float core=difference(ca,cb);
#if DUAL_MODE == 1
    return core;
#else
    float sides=0;
    [unroll] for(int axis=0;axis<2;axis++){
        float2 s=axis?float2(0,1.5):float2(1.5,0);
        float l=difference(colorAt(a-s,false),colorAt(b-s,true));
        float r=difference(colorAt(a+s,false),colorAt(b+s,true));
        // One adjacent sample can lie on another surface.
        sides+=min(l,r)+.20*max(l,r);
    }
    return .6*core+.17*sides;
#endif
}
float3 choosePath(float2 p,float3 base,Candidate a,Candidate b,float miss){
    if(a.f1.z<.017 || a.f1.w>0 || b.f1.w>0 || miss<.16)return base;
    float2 da=(a.opposite-p)/PHASE.y,db=(p-b.opposite)/PHASE.x;
    float dist=length(da-db);
    if(dist<.9 || dist>58)return base;
    float2 a0=p-PHASE.x*da,a1=a.opposite;
    float2 b0=b.opposite,b1=p+PHASE.y*db;
    float2 pad=1.5;
    if(any(min(min(a0,a1),min(b0,b1))<pad) ||
       any(max(max(a0,a1),max(b0,b1))>float2(size)-1-pad))return base;
    float3 l0=colorAt(a0,false),l1=colorAt(a1,true);
    float3 r0=colorAt(b0,false),r1=colorAt(b1,true);
    float ca=pairCost(a0,a1,l0,l1);
    float cb=pairCost(b0,b1,r0,r1);
    float err=min(ca,cb),adv=abs(ca-cb);
    float3 choice=ca<cb ? l0*PHASE.y+l1*PHASE.x : r0*PHASE.y+r1*PHASE.x;
    float w=saturate((adv-.008)*14)*saturate(1.1-6*err);
    w*=saturate((a.f1.z-.017)*12)*saturate((dist-.9)*.45);
#if DUAL_MODE == 3
    // Require support from at least one end of a potentially occluded path.
    float2 v=(ca<cb)?da:db;
    float f=length(motion(p-PHASE.x*v,false)-v);
    float r=length(motion(p+PHASE.y*v,true)+v);
    w*=saturate(1.4-min(f,r)/(1.1+.04*length(v)));
    w*=saturate((a.f1.y+.04*miss-.035)*8);
#endif
    return lerp(base,choice,w*min(.72,.058/max(.001,difference(base,choice))));
}
