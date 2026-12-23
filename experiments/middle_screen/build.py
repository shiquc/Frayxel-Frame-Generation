"""Isolated standard-mode intermediate motion search trials."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from experiments.flow12.build import edit
from experiments.sparse_candidates.build import ROOT, specialize as fine
from experiments.trajectory import build as builder

METHODS = ("base", "split", "rows", "small", "ring", "flat")


def specialize(source, method):
    src = fine(source, "split")
    start = src.index("    [loop] for (int y = -radius;", src.index("float2 search("))
    end = src.index("#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)\n    if (coarsest)", start)
    loop = src[start:end]
    if method in ("rows", "small"):
        # The Y component alone bounds the nonnegative penalty in the whole row.
        guard = "!defined(FX_FLOW_COARSE) && !defined(FX_PERFORMANCE)"
        if method == "small":
            guard += " && !defined(FX_SPARSE_GRID)"
        marker = "        [loop] for (int x = -radius; x <= radius; ++x) {"
        replacement = edit(loop, marker, f"""#if {guard}
        float rowBound = strength * abs((base.y + y) - prior.y);
        [branch] if (!coarsest && cost + 0.00001 < rowBound) continue;
#endif
""" + marker)
    elif method in ("flat", "ring"):
        # A matched control isolates flat traversal from actually skipping the ring.
        gate = "" if method == "flat" else """
    float2 gap = abs(base - prior);
    float lower = strength * (1.0 - max(gap.x, gap.y));
    [branch] if (cost + 0.00001 >= lower)"""
        replacement = """#if defined(FX_SPARSE_GRID) && !defined(FX_PERFORMANCE)
    float centerCost = patchCost(p, base, reverse, spacing) + strength * length(base - prior);
    bool centerWon = centerCost < cost;
    if (centerWon) { best = base; cost = centerCost; }
""" + gate + """
    {
        [loop] for (int j = 0; j < 8; ++j) {
            // Row-major neighbors, skipping the center. On a tie, restore the
            // original order: zero, first four, center, last four.
            int index = j + (j >= 4 ? 1 : 0);
            float2 d = base + float2(index % 3 - 1, index / 3 - 1);
            float trial = patchCost(p, d, reverse, spacing) + strength * length(d - prior);
            if (trial < cost || (j < 4 && centerWon && trial == cost)) {
                best = d;
                cost = trial;
                centerWon = false;
            }
        }
    }
#else
""" + loop + "#endif\n"
    else:
        raise ValueError(method)
    return edit(src, loop, replacement)


def build(work, release, method):
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        builder.candidate = lambda src: specialize(src, method)
        builder.build(folder, release)
        for ext in (".dll", ".hlsl"):
            shutil.copy2(folder / ("trial"+ext), work / (method+ext))


if __name__ == "__main__":
    work, release, prior = (Path(p).resolve() for p in sys.argv[1:])
    if ROOT in (work, *work.parents) or work in (release, prior):
        raise ValueError("Use a separate external directory")
    source = (ROOT / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
    if (prior/"split.hlsl").read_text(encoding="utf8") != fine(source, "split"):
        raise ValueError("Mismatched final-grid shader")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(release/"frayxel_gpu.dll", work/"base.dll")
    shutil.copy2(release/"midpoint.hlsl", work/"base.hlsl")
    for ext in (".dll", ".hlsl"):
        shutil.copy2(prior/("split"+ext), work/("split"+ext))
    with ProcessPoolExecutor(2) as pool:
        jobs = [pool.submit(build, work, release, m) for m in METHODS[2:]]
        for job in jobs:
            job.result()
