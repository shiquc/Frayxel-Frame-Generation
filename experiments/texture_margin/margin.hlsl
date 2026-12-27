// Bound the loss in the original regularized luma cost, including the motion prior.
// Run two independent reductions over the same candidates, never gate against
// the previous winner, which could drift through a chain of near-ties.
float2 scorePair(float2 p, float2 d, bool reverse, float spacing) {
    float4 s = splitCosts(p, d, spacing);
    return reverse ? s.yw : s.xz;
}

float2 limitedSearch(float2 p, float2 prior, bool reverse) {
    float spacing = max(size.x, size.y) > 100 ? 1.85 : 1.5;
    float strength = lerp(0.003, 0.12, saturate(length(prior)));
    float2 init = scorePair(p, 0, reverse, spacing);
    [branch] if (init.x == 0) return 0;
    float cost = init.x + strength * min(length(prior), 4) * saturate(init.x * 8);
    float2 best = 0, guided = 0;
    float guidedLuma = cost, guidedCost = cost + init.y;
    float2 base = round(prior);

    // INSERT_TRIALS

    float limit = cost + min(0.10, 0.08 * cost);
    return guidedLuma <= limit ? guided : best;
}
