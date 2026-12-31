// SDR only. microai.export binds FRAYXEL_SCORE to score519 or score509.
// raw is the unwarped phase blend. rgb is the current motion-compensated result.
// motion = float4(a.f1.y, min(residual.x,residual.y), max(residual.x,residual.y), saturate(miss)).
float frayxelRange(float3 v) {
    return max(v.r, max(v.g, v.b)) - min(v.r, min(v.g, v.b));
}

float3 frayxelRestore(float3 rgb, float3 raw, float2 phase, float endpointDelta, float4 motion) {
    float3 delta = raw - rgb;
    float chroma = frayxelRange(raw);
    float separation = frayxelRange(delta);
    [branch] if (endpointDelta < .10 && chroma > .135 + 2 * endpointDelta &&
                 chroma > .21 && separation > .065) {
        float rawPeak = max(raw.r, max(raw.g, raw.b));
        float rgbPeak = max(rgb.r, max(rgb.g, rgb.b));
        float4 a = float4(chroma, abs(dot(delta, float3(.25, .5, .25))),
                          abs(rawPeak - rgbPeak), endpointDelta);
        float3 d = abs(delta);
        float4 b = float4(separation, frayxelRange(rgb), max(d.r, max(d.g, d.b)),
                          4 * phase.x * phase.y);
        float weight = b.w * FRAYXEL_SCORE(a, b, motion, 0);
        weight = min(weight, max(motion.x, motion.y) / max(b.z, 1e-5));
        rgb = lerp(rgb, raw, weight);
    }
    return rgb;
}
