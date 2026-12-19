// Fit screen motion for yaw in full-resolution pixels. With x,y measured
// from screen centre in widths, v = (centre + k*x*x, k*x*y). Using the
// antisymmetric part of the bidirectional field cancels second-order terms.
groupshared float4 moments[256];

float4 reduceYaw(float4 x, uint lane) {
    moments[lane] = x;
    GroupMemoryBarrierWithGroupSync();
    [unroll] for (uint step = 128; step > 0; step >>= 1) {
        if (lane < step) moments[lane] += moments[lane + step];
        GroupMemoryBarrierWithGroupSync();
    }
    float4 total = moments[0];
    GroupMemoryBarrierWithGroupSync();
    return total;
}

void fitYaw(uint2 p, uint lane) {
    float2 uv = (p + 0.5) / 16.0;
    float2 r = (uv - 0.5) * float2(size) / size.x;
    float4 field = vectors.SampleLevel(linearClamp, uv, 0);
    float2 v = (field.xy - field.zw) * (coarsest ? 1.0 : 0.5);
    float2 basis = r.x * r;
    float speed = abs(v.x);
    float ok = speed > 0.008 * size.x && speed < 0.26 * size.x &&
               abs(field.x + field.z) < 0.65 * speed && abs(v.y) < 0.5 * speed ? 1 : 0;
    // A moving foreground can otherwise pull the initial fit far enough
    // away from the background that the second pass rejects both layers.
    float majority = reduceYaw(float4(ok * sign(v.x), 0, 0, 0), lane).x;
    ok *= v.x * majority > 0 ? 1 : 0;
    // Refit after excluding foreground and mismatches. A constant horizontal
    // translation has zero curvature even when its speed is large.
    float2 model = 0;
    [unroll] for (uint i = 0; i < 2; ++i) {
        float4 m = reduceYaw(ok * float4(1, basis.x, dot(basis,basis), v.x), lane);
        float rhs = reduceYaw(float4(ok * dot(basis, v), 0, 0, 0), lane).x;
        float det = m.x * m.z - m.y * m.y;
        model = float2(m.z * m.w - m.y * rhs, m.x * rhs - m.y * m.w) / max(det, 0.001);
        float2 error = v - (float2(model.x, 0) + model.y * basis);
        float tolerance = max(2.5, 0.12 * speed);
        ok *= dot(error, error) < tolerance * tolerance ? 1 : 0;
    }
    float count = reduceYaw(float4(ok, 0, 0, 0), lane).x;
    if (!lane) {
        bool turn = count >= 128 && model.x * model.y > 0 &&
                    abs(model.y) > abs(model.x) && abs(model.y) < 10 * abs(model.x);
        nextLuma[uint2(0, 0)] = turn ? model : 0;
    }
}

float2 turnOrigin(float2 p) {
#if defined(FX_TIMED) && defined(FX_FLOW_ONLY) && defined(FX_AUTO_CUT)
    [branch] if (weights[30].y <= 0.3 || weights[30].y >= 0.7) return p;
    float2 model = luma[uint2(0, 0)];
    [branch] if (model.y == 0) return p;
    float2 r = (p + 0.5 - 0.5 * size) / size.x;
    float2 curve = model.y * r.x * r;
    float2 expected = float2(model.x, 0) + curve;
    float2 local = (motion(p, false) - motion(p, true)) * 0.5;
    float2 err = abs(local - expected);
    float trust = saturate(2 - max(err.x, err.y) / max(2, abs(expected.x) * 0.12));
    // At either third t*(1-t)/2 = 1/9. Inverse-map the target onto
    // the original linearly interpolated trajectory, then warp as usual.
    float2 offset = (model.y / (9 * size.x)) * r * (float2(2, 1) * model.x + 2 * curve.x);
    return p + trust * offset;
#else
    return p;
#endif
}
