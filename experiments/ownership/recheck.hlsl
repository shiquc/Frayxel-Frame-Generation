// Isolated D3D11 test. Re-evaluate motion at one pyramid level before propagation.
cbuffer Settings : register(b0) {
    uint2 size;
    uint level;
    uint mode;
#ifdef SHARED_FRAME
    float hasHistory;
#endif
};
#ifdef SHARED_FRAME
Texture2D<float4> previous : register(t4);
#endif
Texture2D<float2> luma : register(t2);
Texture2D<float4> grid : register(t3);
SamplerState linearClamp : register(s0);
RWTexture2D<float4> result : register(u1);

float2 vectorAt(float2 p, bool rev) {
    float4 g = grid.SampleLevel(linearClamp, (p + 0.5) / (4.0*((size+3)/4)), 0);
    return rev ? g.zw : g.xy;
}

float light(float2 p, bool rev) {
    float2 s = luma.SampleLevel(linearClamp, (p + 0.5) / size, 0);
    return rev ? s.y : s.x;
}

// Compact footprint limits background influence when the target is small.
float cost(float2 p, float2 v, bool rev) {
    float total = 0;
    [unroll] for (int i = 0; i < 9; ++i) {
        float2 q = p + 1.5 * (float2(i%3, i/3) - 1);
        float gap = abs(light(q, rev) - light(q + v, !rev));
        total += gap * (i == 4 ? 2 : 1);
    }
    return total;
}

float2 repair(float2 p, float2 v, bool rev) {
    float original = cost(p, v, rev);
#ifdef PRESERVE_SLOW
    [branch] if (dot(v,v) <= 16 || original < 0.22 || length(v + vectorAt(p+v, !rev)) < 1.25) return v;
#else
    [branch] if (original < 0.22 || length(v + vectorAt(p+v, !rev)) < 1.25) return v;
#endif
    float best = original;
    float2 candidate = v;
#ifdef FULL_SEARCH
    [loop] for (int y = -6; y <= 6; ++y) {
        [loop] for (int x = -6; x <= 6; ++x) {
            float2 d = float2(x,y);
            float score = cost(p, d, rev);
            if (score < best) {
                best = score;
                candidate = d;
            }
        }
    }
#else
    // Mode 3 samples opposite vectors. Modes 1 and 2 search around zero.
    int radius = mode == 1 ? 2 : mode == 2 ? 3 : 1;
    [loop] for (int y = -radius; y <= radius; ++y) {
        [loop] for (int x = -radius; x <= radius; ++x) {
            float2 o = float2(x,y);
            float2 d = mode == 3 ? -vectorAt(p + 4 * o, !rev) : o * (mode == 1 ? 3 : 2);
            float score = cost(p, d, rev);
            if (score < best) {
                best = score;
                candidate = d;
            }
        }
    }
    float2 seed = round(candidate);
    [loop] for (int k = 0; k < 9; ++k) {
        float2 d = seed + float2(k % 3, k / 3) - 1;
        float score = cost(p, d, rev);
        if (score < best) {
            best = score;
            candidate = d;
        }
    }
#endif
    float2 q = p + candidate;
    if (best > 0.6 * original || best > 0.30 || any(q < 2) || any(q > float2(size)-3)) return v;
#ifdef FULL_SEARCH
    if (mode == 1) return candidate;
    // Check support at the destination, even if its selected vector is wrong.
    float2 back = vectorAt(q, !rev);
    if (length(candidate + back) <= 1.75) return candidate;
    if (mode == 2 || best > 0.70 * cost(q, back, !rev)) return v;
    // Verify a broader footprint to reject chance local matches.
    float before = cost(p, v, rev);
    float after = best;
    [unroll] for (int k = 0; k < 4; ++k) {
        float2 r = p + (k < 2 ? float2(4,0) : float2(0,4)) * ((k & 1) ? 1 : -1);
        before += cost(r, v, rev);
        after += cost(r, candidate, rev);
    }
    return after < 0.70 * before ? candidate : v;
#else
#ifdef PRESERVE_SLOW
    if (length(candidate-v) < 3 || dot(candidate,candidate) >= dot(v,v)) return v;
#endif
    float2 back = vectorAt(q, !rev);
#ifdef NEIGHBOR_SUPPORT
    [branch] if (length(candidate + back) > 1.75) return v;
    // A single convincing return trip can still hit repeated scenery.
    // Ask a neighboring patch and its own reverse vector to confirm the shift.
    int support = 0;
    [unroll] for (int k = 0; k < 4; ++k) {
        float2 offset = (k < 2 ? float2(4,0) : float2(0,4)) * ((k & 1) ? 1 : -1);
        float2 r = p + offset;
        float2 dst = r + candidate;
        float2 rv = vectorAt(dst, !rev);
        float score = cost(r, candidate, rev);
        support += all(dst >= 2) && all(dst <= float2(size)-3) &&
                   length(candidate+rv) <= 2.5 && score < 0.36 &&
                   score < 0.85 * cost(r, v, rev);
    }
    if (support == 0) return v;
#ifdef SHARED_FRAME
    // P -> A -> B. Compare both proposals on A, in the direction of playback.
    if (hasHistory > 0) {
        float2 a = rev ? q : p;
        float4 prior = previous.SampleLevel(linearClamp, (a + 0.5) / (4.0*((size+3)/4)), 0);
        float speed = length(prior.zw);
        float2 next = rev ? -candidate : candidate;
        if (prior.x < 16384 && speed > 1 && length(next + prior.zw) > max(2.0, 0.5*speed))
            return v;
    }
#endif
#endif
    return length(candidate + back) <= 1.75 ? candidate : v;
#endif
}

[numthreads(8,8,1)]
void correct(uint2 id : SV_DispatchThreadID) {
    uint2 extent = (size+3)/4;
    if (any(id >= extent)) return;
    float4 v = grid[id];
    if (any(id == 0) || any(id+1 >= extent) || v.x >= 16384) {
        result[id] = v;
        return;
    }
    float2 p = id*4.0 + 1.5;
    result[id] = float4(repair(p, v.xy, false), repair(p, v.zw, true));
}
