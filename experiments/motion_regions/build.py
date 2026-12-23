"""D3D11 SDR standard experiments, always built from independent v0.7.5 copies."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from experiments.flow12.build import edit
from experiments.trajectory import build as builder

ROOT = Path(__file__).resolve().parents[2]
METHODS = ("base", "axis", "pyramid", "dual")
FOLLOW = ("base", "dual", "local", "wide")


def specialize(src, method):
    if method not in METHODS[1:] + FOLLOW[2:]:
        raise ValueError(method)
    # Reuse the four coarse neighbors which already stabilize the prediction.
    src = edit(src, "float4 consistentPrior(float2 p) {",
               "float4 consistentPrior(float2 p, out float4 jump) {")
    marker = "    float4 lo = max(min(a,b), min(c,d)), hi = min(max(a,b), max(c,d));"
    src = edit(src, marker, """    float4 dx = a-b, dy = c-d;
    jump = 4.0 * float4(dot(dx.xy,dx.xy), dot(dy.xy,dy.xy),
                        dot(dx.zw,dx.zw), dot(dy.zw,dy.zw));
""" + marker)
    src = edit(src, "    if (!coarsest) prior = 2 * consistentPrior((p + 0.5) * 0.5 - 0.5);",
               """    float4 jump = 0;
    if (!coarsest) prior = 2 * consistentPrior((p + 0.5) * 0.5 - 0.5, jump);""")
    src = edit(src, "float2 search(float2 p, float2 prior, bool reverse) {",
               "float2 search(float2 p, float2 prior, bool reverse, float2 jump) {")
    src = edit(src, "    nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));",
               """    nextVectors[id] = float4(search(p, prior.xy, false, jump.xy),
                             search(p, prior.zw, true, jump.zw));""")
    for prefix in ("float2 patchCosts(float2 center, float2 delta, ",
                   "float patchCost(float2 center, float2 delta, bool reverse, "):
        src = edit(src, prefix+"float spacing) {", prefix+"float2 spacing) {")
    src = edit(src, "            float stepSize = spacing;", "            float2 stepSize = spacing;")
    src = edit(src, "            if (x * y == 0 && spacing > 3) stepSize = 12;",
               """            if (x * y == 0)
                stepSize = float2(spacing.x > 3 ? 12 : spacing.x, spacing.y > 3 ? 12 : spacing.y);""")
    marker = "    float2 best = 0;\n    float strength = lerp(0.003, 0.12, saturate(length(prior)));"
    start = src.index("    float spacing =", src.index("    // Use a single footprint"))
    end = src.index(marker, start)
    block = src[start:end].replace("float spacing =", "float2 spacing =")
    block += """#if defined(FX_FINE_GRID) && !defined(FX_PERFORMANCE)
    // Narrow only across a motion discontinuity. Do not rescale displacement.
    spacing = float2(jump.x >= 16 ? 1.5 : spacing.x, jump.y >= 16 ? 1.5 : spacing.y);
"""
    if method == "pyramid":
        block += """#elif defined(FX_SPARSE_GRID) && !defined(FX_PERFORMANCE)
    spacing = float2(jump.x >= 9 ? 1.0 : spacing.x, jump.y >= 9 ? 1.0 : spacing.y);
"""
    src = src[:start] + block + "#endif\n" + src[end:]
    if method in ("dual", "local", "wide"):
        # Keep the original two coarse proposals. Where their displacements
        # differ substantially, let each compete in its own one-pixel vicinity.
        marker = "    float2 grid = (p + 0.5) / 8;\n    [loop] for (int j = 0; j < 2; ++j) {"
        src = edit(src, marker, "    float2 layer0 = 0, layer1 = 0;\n"+marker)
        marker = "        float trial = patchCost(p, d, reverse, spacing) + 0.01 * min(length(d - prior), 4);"
        src = edit(src, marker, """        if (j == 0) layer0 = d; else layer1 = d;
""" + marker)
        marker = "#else\n#ifdef FX_SPARSE_GRID\n    const int radius = 1;"
        src = edit(src, marker, """#ifndef FX_PERFORMANCE
    [branch] if (max(jump.x,jump.y) >= 16 && cost > 0.18 &&
                 dot(layer0-layer1,layer0-layer1) >= 16) {
        [loop] for (int k = 0; k < 8; ++k) {
            float2 axis = (k & 2) ? float2(0,1) : float2(1,0);
            float2 d = (k < 4 ? layer0 : layer1) + ((k & 1) ? axis : -axis);
            float trial = patchCost(p, d, reverse, spacing)
                        + 0.01 * min(length(d-prior),4) + 0.035;
            if (trial < cost) {
                cost = trial;
                best = d;
            }
        }
    }
#endif
""" + marker)
    if method in ("local", "wide"):
        src = edit(src, "    spacing = float2(jump.x >= 16 ? 1.5 : spacing.x, jump.y >= 16 ? 1.5 : spacing.y);",
                   "    // Keep the shipping footprint for both motion hypotheses.")
    if method == "wide":
        src = edit(src, """        [loop] for (int k = 0; k < 8; ++k) {
            float2 axis = (k & 2) ? float2(0,1) : float2(1,0);
            float2 d = (k < 4 ? layer0 : layer1) + ((k & 1) ? axis : -axis);""",
                   """        [loop] for (int k = 0; k < 48; ++k) {
            int index = k % 24;
            if (index >= 12) ++index;
            float2 offset = float2(index % 5 - 2, index / 5 - 2);
            float2 d = (k < 24 ? layer0 : layer1) + offset;""")
    return src


def build(work, release, method):
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        builder.candidate = lambda src: specialize(src, method)
        builder.build(folder, release)
        for ext in (".dll", ".hlsl"):
            shutil.copy2(folder / ("trial"+ext), work / (method+ext))


if __name__ == "__main__":
    work, release = (Path(p).resolve() for p in sys.argv[1:3])
    if ROOT in (work, *work.parents) or work == release:
        raise ValueError("Use an external experiment folder")
    work.mkdir(parents=True, exist_ok=True)
    follow = sys.argv[3:] == ["--follow"]
    if not follow:
        shutil.copy2(release/"frayxel_gpu.dll", work/"base.dll")
        shutil.copy2(release/"midpoint.hlsl", work/"base.hlsl")
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(build, work, release, m) for m in (FOLLOW[2:] if follow else METHODS[1:])]
        for job in jobs:
            job.result()
