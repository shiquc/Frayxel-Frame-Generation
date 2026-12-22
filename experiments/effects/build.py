"""Isolated D3D11 SDR probes and one highlight experiment. Build outside the repo."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from experiments.flow12.build import edit
from experiments.trajectory import build as builder


def specialize(src, name):
    anchor = "    rgb = lerp(rgb, raw, fallback);"
    if name == "trial":
        # Test whether a very bright endpoint is being lost to motion compensation.
        # No reference image or region coordinates reach the shader.
        code = """
    float peak = max(raw.r, max(raw.g, raw.b));
    float loss = peak - max(rgb.r, max(rgb.g, rgb.b));
    float keep = saturate(4 * (peak - 0.45)) * saturate(5 * (loss - 0.12));
    rgb = lerp(rgb, raw, 0.5 * keep);"""
    else:
        # Same flow and cut handling. Read a composition stage as RGBA8.
        if name in ("warpA", "warpB", "warp"):
            marker = "    float2 residual = repairPair(a, b, difference(left, right));"
            src = edit(src, marker, "    float2 residual = 0;")
            # Skip HUD protection for the pre-repair measurements.
            m = "    a.f1.yz = float2(difference(a.rgb, b.rgb), difference(left, right));"
            src = edit(src, m, "#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)\n"
                       "    return residual;\n#endif\n" + m)
        expr = {"warpA": "a.rgb", "warpB": "b.rgb"}.get(name,
                "a.rgb * PHASE.y + b.rgb * PHASE.x")
        code = "\n    rgb = " + expr + ";"
    return edit(src, anchor, anchor + """
#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)""" + code + """
#endif""")


def build(work, release, name):
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        builder.candidate = lambda src: specialize(src, name)
        builder.build(folder, release)
        for ext in (".dll", ".hlsl"):
            (folder / ("trial" + ext)).replace(work / (name + ext))
            if name == "trial":
                (folder / ("base" + ext)).replace(work / ("base" + ext))
        if name == "trial":
            shutil.copy2(release / "frayxel_flow_probe.dll", work / "probe.dll")
            shutil.copy2(release / "midpoint.hlsl", work / "probe.hlsl")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("release", type=Path)
    args = p.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(build, work, args.release.resolve(), name)
                for name in ("trial", "warp", "repaired", "warpA", "warpB")]
        for job in jobs:
            job.result()
