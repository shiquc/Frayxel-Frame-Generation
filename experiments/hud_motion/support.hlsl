// Lite already checks the centre. Require evidence at multiple neighbours.
#if defined(LOCAL_MOTION) || defined(LOCAL_PATCH) || defined(LOCAL_MUTUAL)
float neighbourhood(uint2 id, float delta, float4 flow, float drift, float residual) {
#else
float neighbourhood(uint2 id, float delta, float4 flow) {
#endif
    int2 p = int2(id);
    float3 a = imageA[p].rgb, b = imageB[p].rgb;
    float evidence = 0, count = 0, second = 0;
    [unroll] for (int i=0; i<4; ++i) {
        int2 offset = i==0 ? int2(1,0) : i==1 ? int2(-1,0) :
                      i==2 ? int2(0,1) : int2(0,-1);
        float3 u = hudSample(p+offset,false), v = hudSample(p+offset,true);
        float3 ea = a-u, eb = b-v;
        float stable = saturate((0.105 - difference(u,v)) * 17);
        count += stable;
        float edge = min(hudMagnitude(ea),hudMagnitude(eb))
                   - 1.4*hudMagnitude(ea-eb) - 0.65*delta;
        second = max(second,min(edge,evidence));
        evidence = max(evidence,edge);
    }
    float keep = saturate((evidence-0.045)*12);
#if defined(LOCAL_MOTION) || defined(LOCAL_PATCH) || defined(LOCAL_MUTUAL)
    float2 sum = flow.xy+flow.zw;
    float speed = max(length(flow.xy),length(flow.zw));
    float consistent = saturate(1.2 - length(sum)/(1.0 + 0.18*speed));
    float agree = saturate((0.11 - residual)*12);
    float moving = max(consistent,agree);
    float thin = saturate((3.25-count)*0.7);
    float unstable = saturate((delta-0.008)*33);
#if defined(LOCAL_MOTION)
    keep *= 1 - moving * max(thin,unstable) * saturate((0.30+delta*3-drift)*5);
#else
    [branch] if (keep>0 && moving>0) {
        float context = 0;
        float2 axis = flow.xy-flow.zw;
        float2 d = axis * rsqrt(max(dot(axis,axis),0.01));
        [unroll] for (int i=0;i<4;++i) {
            int2 q = p + int2(round((i<2 ? d : float2(-d.y,d.x)) * (i%2==0 ? 3 : -3)));
            float3 x = hudSample(q,false), y = hudSample(q,true);
            float local = difference(x,y);
#ifdef LOCAL_MUTUAL
            float warped = max(difference(x,colorAt(float2(q)+flow.xy,true)),
                               difference(y,colorAt(float2(q)+flow.zw,false)));
            context += saturate((local-warped-0.012)*10);
#else
            context += saturate((local-0.055)*11);
#endif
        }
#ifdef LOCAL_MUTUAL
        float confidence = saturate((context-0.35)*0.65);
        keep *= 1 - moving*max(confidence,thin*unstable);
#else
        float confidence = saturate((context-0.9)*0.58);
        keep *= 1 - moving*max(thin,unstable)*max(confidence,unstable);
#endif
    }
#endif
#elif defined(LOCAL_COUNT)
    keep *= saturate((count-1.4)*0.82);
#elif defined(LOCAL_PAIR)
    keep *= max(saturate((second-0.048)*10),saturate((count-2.25)*0.95));
#elif defined(LOCAL_RING)
    [branch] if (keep>0) {
        float outer = 0;
        [unroll] for (int j=0; j<4; ++j) {
            int2 q = p + int2(j&1 ? 3 : -3,j&2 ? 3 : -3);
            outer += saturate((0.115-difference(hudSample(q,false),hudSample(q,true)))*13);
        }
        keep *= saturate((count+outer-2.4)*0.70);
    }
#elif defined(LOCAL_SHIFT)
    // Reject an apparent miss if a subpixel error explains the projection.
    [branch] if (keep>0) {
        float2 d = flow.xy-flow.zw;
        float2 stepDir = d * rsqrt(max(dot(d,d),0.01)) * 0.80;
        float2 q = float2(id) + flow.xy, r = float2(id) + flow.zw;
        float fa = min(difference(a,colorAt(q-stepDir,true)),difference(a,colorAt(q+stepDir,true)));
        float fb = min(difference(b,colorAt(r-stepDir,false)),difference(b,colorAt(r+stepDir,false)));
        keep *= saturate((min(fa,fb)-0.02-delta*0.5)*20);
    }
#endif
    return keep;
}
