float sourceLuma(float2 pointAt, bool rev) {
    float2 l = luma.SampleLevel(linearClamp, (pointAt+0.5)/size, 0);
    return rev ? l.y : l.x;
}

// Shift only the brightness stencil. Grid addresses and motion proposals
// continue to refer to the original centre. Use the same offset for all costs.
float2 samplingCenter(float2 p, bool rev) {
#ifdef FIXED
    return p+float2(1,0);
#else
    float centre = sourceLuma(p,rev);
    float2 left = abs(float2(sourceLuma(p-float2(1.5,0),rev),sourceLuma(p-float2(0,1.5),rev))-centre);
    float2 right = abs(float2(sourceLuma(p+float2(1.5,0),rev),sourceLuma(p+float2(0,1.5),rev))-centre);
    float2 bias = left-right;
    float2 w = saturate((abs(bias)-0.025)*9);
#ifdef STEEP
    w *= saturate(1-12*min(left,right));
#endif
#ifdef AXIS
    w *= float2(w.x>w.y,w.y>w.x);
#endif
#ifdef TOWARD
    w = -w;
#endif
    return p+sign(bias)*w*AMP;
#endif
}
