"""Isolated color selection trials for the v0.7.1 standard D3D11 composer."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

NAMES = ("leak", "fit", "relative", "guard")
GUARD = "#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)"


def specialize(source, name):
    if name not in NAMES:
        raise ValueError(name)
    pair = """    a.rgb = lerp(a.rgb, fromB, repairWeight(errB, errA, mismatch));
    b.rgb = lerp(b.rgb, fromA, repairWeight(errA, errB, mismatch));"""
    code = """    float replaceA = repairWeight(errB, errA, mismatch);
    float replaceB = repairWeight(errA, errB, mismatch);
"""
    if name == "fit":
        code += """    // A similar color may come from the wrong surface. Use the donor's
    // existing positional miss, allowing a pixel of interpolation error.
    replaceA *= saturate(1.25 - 0.25 * b.f0.z);
    replaceB *= saturate(1.25 - 0.25 * a.f0.z);
"""
    if name == "guard":
        # Use the original screen-space samples already needed by fallback and HUD.
        source = edit(source, "float2 repairPair(inout Candidate a, inout Candidate b) {",
                      "float2 repairPair(inout Candidate a, inout Candidate b, float delta) {")
        source = edit(source, """    float2 residual = repairPair(a, b);
    float3 left = imageA[p].rgb;
    float3 right = imageB[p].rgb;""", """    float3 left = imageA[p].rgb;
    float3 right = imageB[p].rgb;
    float2 residual = repairPair(a, b, difference(left, right));""")
        code += """    // Preserve stationary ink and accurate endpoint color matches.
    // Either can explain a good repair despite an inaccurate geometric fit.
    float uncertainty = saturate(16 * min(delta, min(errA, errB)) - 0.25);
    replaceA *= 1 - uncertainty * saturate(0.25 * b.f0.z - 0.25);
    replaceB *= 1 - uncertainty * saturate(0.25 * a.f0.z - 0.25);
"""
    if name == "relative":
        code += """    // Preserve the original sample only if its warp lands closer
    // to the target than the donor. Ignore subpixel differences.
    float gap = a.f0.z - b.f0.z;
    replaceA *= a.f1.w ? 1 : saturate(1.5 + 0.5 * gap);
    replaceB *= b.f1.w ? 1 : saturate(1.5 - 0.5 * gap);
"""
    code += """    a.rgb = lerp(a.rgb, fromB, replaceA);
    b.rgb = lerp(b.rgb, fromA, replaceB);"""
    source = edit(source, pair, f"{GUARD}\n{code}\n#else\n{pair}\n#endif")
    if name == "leak":
        support = """    a.rgb = lerp(a.rgb, fromA, errA < 1 ? support : 0);
    b.rgb = lerp(b.rgb, fromB, errB < 1 ? support : 0);"""
        source = edit(source, support, GUARD + """
    // Do not blend the rejected trajectory back into the repaired color.
    a.rgb = lerp(a.rgb, fromA, errA < 1 ? support * (1 - replaceA) : 0);
    b.rgb = lerp(b.rgb, fromB, errB < 1 ? support * (1 - replaceB) : 0);
#else
""" + support + "\n#endif")
    return source


def build(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], src)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_text(specialize(shader.read_text(encoding="utf8"), name), encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DFRAYXEL_AUTO_PAN=ON",
                        "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_gpu", "--parallel", "3"], check=True)
        shutil.copy2(shader, folder / (name + ".hlsl"))
        shutil.copy2(dest / "Release/frayxel_gpu.dll", folder / (name + ".dll"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("name", choices=NAMES)
    args = p.parse_args()
    build(args.folder.resolve(), args.name)
