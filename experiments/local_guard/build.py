"""Isolated SDR experiment using existing per-pixel signals only."""
from pathlib import Path
import sys
from experiments.trajectory import build as builder
from experiments.flow12.build import edit


def candidate(src):
    anchor = '    rgb = lerp(rgb, raw, fallback);'
    return edit(src, anchor, anchor + """
#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)
    // Prefer stable input colors only when the two warps disagree and miss.
    float stable = saturate((0.08 - a.f1.z) * 16);
    float conflict = saturate((a.f1.y - 0.12) * 6);
    float protect = stable * conflict * saturate(miss - 0.5);
    rgb = lerp(rgb, raw, 0.5 * protect);
#endif""")


if __name__ == '__main__':
    builder.candidate = candidate
    builder.build(*(Path(p).resolve() for p in sys.argv[1:]))
