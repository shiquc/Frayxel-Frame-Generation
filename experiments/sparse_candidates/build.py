"""D3D11 standard final-grid candidate screens. Only modify temporary copies."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from experiments.flow12.build import edit
from experiments.sparse_budget.build import specialize as previous
from experiments.trajectory import build as builder

ROOT = Path(__file__).resolve().parents[2]
TRIALS = ("unique", "bound", "joint", "stack")
FOLLOWUP = ("split", "split_skip")


def specialize(src, name):
    if name in ("stack", "split_skip"):
        src = previous(src, "skip")
    if name in FOLLOWUP:
        # Evaluate the center as before. Pay for a single branch outside the
        # four axial trials instead of testing the bound in every iteration.
        anchor = "    [loop] for (int i = 0; i < 5; ++i) {"
        end = "#endif\n    // Take the nearest coarse vector"
        loop = src[src.index(anchor):src.index(end)]
        body = loop.replace("i = 0;", "i = 1;").replace(
            "i == 0 ? float2(0, 0) :\n                        ", "")
        src = edit(src, loop, """    float centerCost = patchCost(p, base, reverse, spacing)
                     + strength * length(base - prior);
    if (centerCost < cost) {
        cost = centerCost;
        best = base;
    }
    float2 fracDist = abs(base - prior);
    float lower = strength * (1.0 - max(fracDist.x, fracDist.y));
    [branch] if (cost + 0.00001 >= lower) {
""" + "".join("    "+line for line in body.splitlines(True)) + "    }\n")
    if name in ("unique", "joint", "stack"):
        # No local zero candidate can beat the original zero score. Keep the two
        # coarse candidates distinct from local trials: their penalties differ.
        anchor = "    [loop] for (int i = 0; i < 5; ++i) {"
        src = edit(src, anchor, """    int begin = all(base == 0) ? 1 : 0;
    [loop] for (int i = begin; i < 5; ++i) {""")
        src = edit(src, """    [loop] for (int j = 0; j < 2; ++j) {
        float2 cell = floor(grid);
        if (j == 1) cell += sign(frac(grid) - 0.5);
        float4 v = atGrid(4 * (cell + 0.5) - 0.5);
        float2 d = 2 * (reverse ? v.zw : v.xy);""", """    float2 cell = floor(grid);
    float4 v0 = atGrid(4 * (cell + 0.5) - 0.5);
    cell += sign(frac(grid) - 0.5);
    float4 v1 = atGrid(4 * (cell + 0.5) - 0.5);
    float2 d0 = 2 * (reverse ? v0.zw : v0.xy);
    float2 d1 = 2 * (reverse ? v1.zw : v1.xy);
    int count = all(d0 == d1) ? 1 : 2;
    [loop] for (int j = 0; j < count; ++j) {
        float2 d = j == 0 ? d0 : d1;""")
    if name in ("bound", "joint", "stack"):
        # After the center, the distance of any axial trial to prior is
        # >= 1 - max(abs(base-prior)). The matching term cannot be negative.
        anchor = "        float2 offset = i == 0 ? float2(0, 0) :"
        src = edit(src, anchor, """        float2 fracDist = abs(base - prior);
        float lower = strength * (1.0 - max(fracDist.x, fracDist.y));
        [branch] if (i > 0 && cost + 0.00001 < lower) break;
""" + anchor)
    return src


def build(work, release, name):
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        builder.candidate = lambda src: specialize(src, name)
        builder.build(folder, release)
        for ext in (".dll", ".hlsl"):
            shutil.copy2(folder / ("trial"+ext), work / (name+ext))


if __name__ == "__main__":
    work, release, old = (Path(p).resolve() for p in sys.argv[1:])
    if ROOT in (work, *work.parents) or work in (old, release):
        raise ValueError("Use a separate external directory")
    work.mkdir(parents=True, exist_ok=True)
    source = (ROOT / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
    if (old/"skip.hlsl").read_text(encoding="utf8") != previous(source, "skip"):
        raise ValueError("Previous skip variant does not match")
    shutil.copy2(release/"frayxel_gpu.dll", work/"base.dll")
    shutil.copy2(release/"midpoint.hlsl", work/"base.hlsl")
    for ext in (".dll", ".hlsl"):
        shutil.copy2(old/("skip"+ext), work/("skip"+ext))
    with ProcessPoolExecutor(2) as pool:
        jobs = [pool.submit(build, work, release, name) for name in TRIALS + FOLLOWUP]
        for job in jobs:
            job.result()
