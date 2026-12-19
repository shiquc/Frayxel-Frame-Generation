"""Isolated D3D11 dev17 variants. No changes to the SDK tree."""

import argparse
from pathlib import Path

from experiments.flow12.build import edit
from experiments.flow14.build import build
from experiments.flow15.build import prepare_variant as prepare_base
from experiments.flow16 import build as edge


def prepare_variant(src, name):
    if name == "combo":
        edge.prepare_variant(src, "grid")
    else:
        prepare_base(src, "base")


def specialize(source, name):
    if name == "combo":
        return edge.specialize(specialize(source, "relative"), "grid")
    if name == "side":
        # f1.w marks the candidate's own sample outside the input. Protect
        # the fixed HUD case (both flags set) and the ordinary two-sided case.
        marker = "    rgb = lerp(rgb, raw, fallback);"
        return edit(source, marker, marker + """
    // A border sample clamped at the texture edge is not another observation.
    // Retain the ordinary blend when the surviving inverse warp also misses.
    float side = a.f1.w - b.f1.w;
    float missVisible = side > 0 ? b.f0.z : a.f0.z;
    float3 visible = side > 0 ? b.rgb : a.rgb;
    rgb = lerp(rgb, visible, abs(side) * saturate(1 - 0.5 * missVisible));""")
    if name == "relative":
        # Keep the default coarse search. Only an explicitly requested wide
        # pass can visit the additional horizontal candidates.
        source = edit(source, "if (any(cost > 1))", "if (any(cost > 0.35))")
        for axis in ("x", "y"):
            source = edit(source, f"if (cost.{axis} > 1 && trial.{axis} < wideCost.{axis})",
                          f"if (cost.{axis} > 0.35 && trial.{axis} < wideCost.{axis})")
        return edit(source, "strength * length(d) + 0.12;", "strength * length(d) + 0.05;")
    raise ValueError(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--names", nargs="+", choices=("side", "relative", "combo"), default=["side", "relative"])
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    build(args.output.resolve(), args.names, args.runtime, specialize, prepare_variant)
