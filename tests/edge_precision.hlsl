// Exercise the production predicates directly, independent of the driver's
// choice of fused instructions and the motion estimator's selected field.
#define FX_FLOW_ONLY 1
#include "../frayxel/midpoint.hlsl"

[numthreads(8, 4, 1)]
void checkEdges(uint2 id : SV_DispatchThreadID) {
    // Signed distance into the image, including the two T600 residuals.
    const float distances[8] = {-0.25f, -0.001f, -2.38418579e-7f, -5.96046448e-8f,
                                 0, 0.00005f, 0.001f, 0.25f};
    float d = distances[id.x];
    float2 p = id.y == 0 ? float2(d, 10) : id.y == 1 ? float2(10, d) :
               id.y == 2 ? float2(size.x - 1 - d, 10) : float2(10, size.y - 1 - d);
    float3 raw = float3(0.125f, 0.5f, 0.875f);
    float3 delta = id.x < 4 ? float3(0, 0, 1.1920929e-7f) : float3(0, 0.001f, 0);
    outputImage[id] = float4(outside(p), insideForReplacement(p),
                             needsBorderRepair(raw + delta, raw, raw),
                             needsBorderRepair(raw, raw - delta, raw));
}
