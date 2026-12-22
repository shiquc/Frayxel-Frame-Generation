"""Build isolated SDR standard-mode probes, never patch the SDK tree."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import sys

from experiments.effects import build as effects
from experiments.flow12.build import edit


def specialize(src, name):
    if name == 'loose':
        src = edit(src, 'all(min(a,b) >= 0.85) && difference(a,b) < 0.125',
                   'all(min(a,b) >= 0.40) && difference(a,b) < 0.125')
        return edit(src, 'imageB[p].rgb) >= 0.95);', 'imageB[p].rgb) >= 0.50);')
    if name == 'hold':
        marker = '    // Solve p = (1-t)*A + t*B for the opposite endpoint.'
        return edit(src, '#ifdef FX_TIMED\n' + marker, """
#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE) && !defined(FX_HDR)
    if (length(samplePos - p) >= 1 &&
        difference(imageA[uint2(p)].rgb, imageB[uint2(p)].rgb) < 0.06)
        samplePos = p;
#endif
#ifdef FX_TIMED
""" + marker)
    if name != 'diag':
        raise ValueError(name)
    # f0.w isn't consumed by the pure flow path. Distances are pre-repair.
    marker = '    c.f1 = float4(outside(end), 0, 0, outside(q));'
    src = edit(src, marker, marker + """
#if defined(FX_FLOW_ONLY) && !defined(FX_PERFORMANCE) && !defined(FX_HDR)
    c.f0.w = length(samplePos - p);
#endif""")
    # Evaluate the probes even on the exact-identity shortcut.
    src = edit(src, 'if (all(atGrid(id) == 0)', 'if (false && all(atGrid(id) == 0)')
    marker = '    rgb = lerp(rgb, raw, fallback);'
    return edit(src, marker, marker + """
#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)
    float3 ca = imageA[id].rgb, cb = imageB[id].rgb;
    int2 pos = int2(id);
    bool adjacent = stableWhite(pos + int2(1,0)) || stableWhite(pos - int2(1,0)) ||
                    stableWhite(pos + int2(0,1)) || stableWhite(pos - int2(0,1));
    uint flags = 128 + (nearWhite(ca,cb) && adjacent ? 1 : 0)
        + (colorStroke(id,ca,cb,difference(ca,cb)) ? 2 : 0)
        + (all(min(ca,cb) >= 0.85) ? 4 : 0) + (adjacent ? 8 : 0)
        + (difference(ca,cb) < 0.125 ? 16 : 0)
        + (difference(ca,cb) < 0.06 ? 32 : 0);
    rgb = float3(flags, min(255.0, floor(a.f0.w*8)), min(255.0, floor(b.f0.w*8))) / 255.0;
#endif""")


def build(work, release, name):
    effects.specialize = specialize
    effects.build(work, release, name)


if __name__ == '__main__':
    work, release, old = [Path(p).resolve() for p in sys.argv[1:]]
    work.mkdir(parents=True, exist_ok=True)
    if (old/'warp.hlsl').read_text(encoding='utf8') != effects.specialize(
            (release/'midpoint.hlsl').read_text(encoding='utf8'), 'warp'):
        raise ValueError('Expected the pre-repair probe from experiments.effects')
    for ext in ('.dll', '.hlsl'):
        shutil.copy2(old/('warp'+ext), work/('warp'+ext))
    shutil.copy2(release/'frayxel_gpu.dll', work/'base.dll')
    shutil.copy2(release/'midpoint.hlsl', work/'base.hlsl')
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(build, work, release, name) for name in ('diag', 'loose', 'hold')]
        for job in jobs:
            job.result()
