// Offline only. One immutable input grid, both directions evaluated independently.
cbuffer Settings : register(b0) {
    uint2 size;
    uint level;
    uint mode;
};
Texture2D<float2> luma : register(t2);
Texture2D<float4> grid : register(t3);
SamplerState linearClamp : register(s0);
RWTexture2D<float4> result : register(u1);

float2 pick(float4 v, bool reverse) {
    return reverse ? v.zw : v.xy;
}
float norm2(float2 v) { return dot(v, v); }

float cycle(float2 p, float2 d, bool reverse) {
    float2 uv = (p + d + 0.5) / (4.0 * ((size + 3) / 4));
    return norm2(d + pick(grid.SampleLevel(linearClamp, uv, 0), !reverse));
}

// Recheck current-frame support on a compact cross around the grid centre.
float matchCost(float2 p, float2 d, bool reverse) {
    float score = 0;
    [unroll] for (int k = 0; k < 5; ++k) {
        float2 q = p + 0.5 + (k == 0 ? 0 : k <= 2 ? float2(k == 1 ? -2 : 2, 0)
                                                  : float2(0, k == 3 ? -2 : 2));
        float2 a = luma.SampleLevel(linearClamp, q / size, 0);
        float2 b = luma.SampleLevel(linearClamp, (q + d) / size, 0);
        score += abs(reverse ? a.y - b.x : a.x - b.y);
    }
    return score;
}

float2 stabilize(float2 p, bool rev, float2 v, float2 a, float2 b, float2 c, float2 d) {
    // Take a real neighbour with at least two agreeing peers. Never average
    // velocities across a silhouette. A fast match has a wider tolerance.
    float2 h[4] = {a,b,c,d};
    float2 best = v;
    float bestRank = 1e9;
    int own = 0;
    [unroll] for (int i = 0; i < 4; ++i) {
        float tol = 2.25 + 0.01 * norm2(h[i]);
        own += norm2(v - h[i]) <= tol;
        float rank = 0;
        int votes = 0;
        [unroll] for (int j = 0; j < 4; ++j) {
            float dist = norm2(h[i]-h[j]);
            votes += dist <= tol;
            rank += min(dist, 4*tol);
        }
        if (votes >= 3 && rank < bestRank) {
            bestRank = rank;
            best = h[i];
        }
    }
    float delta = norm2(best - v);
    bool flip = dot(v, best) < 0 && norm2(v) >= 1 && norm2(best) >= 1;
    [branch] if (own > (mode == 3 ? 1 : 0) || delta < max(4.0, 0.09 * norm2(best)) ||
                 (mode == 1 && !flip) || any(p + best < 0) || any(p + best >= size)) return v;
    float before = cycle(p, v, rev);
    float after = cycle(p, best, rev);
    // Reliable bidirectional matches and exact stationary patches stay intact.
    [branch] if (before < 2.25 || after > min(0.4 * before, 4 + 0.01 * norm2(best))) return v;
    float oldCost = matchCost(p, v, rev);
    float newCost = matchCost(p, best, rev);
    if (oldCost < 0.035 || newCost > oldCost + (mode == 3 ? 0.08 : 0.0)) return v;
    return best;
}

[numthreads(8,8,1)]
void correct(uint2 id : SV_DispatchThreadID) {
    uint2 extent = (size + 3) / 4;
    if (any(id >= extent)) return;
    float4 v = grid[id];
    if (any(id == 0) || any(id + 1 >= extent) || v.x >= 16384) {
        result[id] = v;
        return;
    }
    float4 a = grid[id-uint2(1,0)], b = grid[id+uint2(1,0)];
    float4 c = grid[id-uint2(0,1)], d = grid[id+uint2(0,1)];
    float2 p = 4.0*id + 1.5;
    result[id] = float4(stabilize(p, false, v.xy, a.xy, b.xy, c.xy, d.xy),
                        stabilize(p, true, v.zw, a.zw, b.zw, c.zw, d.zw));
}
