"""Isolated D3D11 composition variants, using the v0.7.1 SDK search settings."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

NAMES = ("bias", "smooth", "probe", "repair")


def specialize(source, name):
    if name not in NAMES:
        raise ValueError(name)
    if name == "repair":
        # Leave high-confidence repairs intact. Fade out a replacement
        # sooner if even the preferred trajectory has a poor color match.
        marker = "    return saturate(16 * margin) * saturate(1 - 3 * error);"
        return edit(source, marker, """#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)
    return saturate(16 * margin) * saturate(1 - 6 * error);
#else
""" + marker + """
#endif""")
    if name == "probe":
        # Save the uncorrected colors, but keep f0.z intact until repair
        # has used the original trajectory miss.
        marker = "    float2 residual = repairPair(a, b, difference(left, right));"
        return edit(source, marker, """#ifdef FX_PROBE_BLEND
    float3 originalA = a.rgb;
    float3 originalB = b.rgb;
#endif
""" + marker + """
#ifdef FX_PROBE_BLEND
    a.f0.xyz = originalA;
    b.f0.xyz = originalB;
#endif""")
    # When both paths have poor endpoint matches, avoid rapidly switching
    # the preferred source as the two residuals trade places.
    marker = "    rgb += bias * (a.rgb - b.rgb);"
    source = edit(source, marker, """#if !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)
    bias *= 1 - saturate(4 * min(residual.x, residual.y) - 0.25);
#endif
""" + marker)
    if name == "smooth":
        # A single bad inverse fit may vary sharply across a silhouette.
        # Use the same fallback cap but ramp it up from both residuals.
        marker = "    rgb = lerp(rgb, raw, fallback);"
        source = edit(source, marker, """#if !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)
    fallback = max(fallback, 0.5 * saturate(4 * error - 0.25));
#endif
""" + marker)
    return source


def build(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], src)
        if name == "probe":
            # Gather must use exactly the same flow graph as SDK composition.
            for file, old, new in (
                ("gpu.cpp", "gpu.prepare(a, b, false, false, false, true);",
                 "gpu.prepare(a, b, false, true);"),
                ("shader_variants.h", '{"gather", {}}', '{"gather", {{"FX_PROBE_BLEND", "1"}}}'),
            ):
                path = src / "native" / file
                path.write_text(edit(path.read_text(encoding="utf8"), old, new), encoding="utf8")
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_text(specialize(shader.read_text(encoding="utf8"), name), encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_gpu", "--parallel", "3"], check=True)
        shutil.copy2(shader, folder / (name + ".hlsl"))
        shutil.copy2(dest / "Release/frayxel_gpu.dll", folder / (name + ".dll"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("name", choices=NAMES)
    args = parser.parse_args()
    build(args.folder.resolve(), args.name)
