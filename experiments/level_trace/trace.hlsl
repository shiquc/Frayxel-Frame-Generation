// Offline probe. All static variables below are private to an invocation.
Texture2D<float4> reference : register(t6);
static float4 goal, nearest;
static float2 distance2;

void startTrace(uint2 id) {
    goal = reference[id];
    nearest = 0;
    // Both directions always start with the zero displacement.
    distance2 = float2(dot(goal.xy,goal.xy), dot(goal.zw,goal.zw));
}

void observe(float2 d, bool reverse) {
    float2 e = d - (reverse ? goal.zw : goal.xy);
    float r = dot(e,e);
    if (reverse) {
        if (r < distance2.y) nearest.zw = d;
        distance2.y = min(distance2.y,r);
    } else {
        if (r < distance2.x) nearest.xy = d;
        distance2.x = min(distance2.x,r);
    }
}

float2 replay(float2 best, float2 target, float2 alt, float r) {
    float limit = weights[0].x;
    float2 e = best - target;
    if (!passValue || target.x >= 30000 || dot(e,e) <= limit) return best;
    if (r <= limit) return passValue == 1 ? alt : best;
    return passValue == 2 ? target : best;
}

float4 finishTrace(float4 v) {
    return float4(replay(v.xy, goal.xy, nearest.xy, distance2.x),
                  replay(v.zw, goal.zw, nearest.zw, distance2.y));
}
