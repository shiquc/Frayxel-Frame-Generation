"""Build independent GPU experiments in disposable copies of the source tree."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.motion10.gate import load
from .train import COLUMNS


def scalar(value):
    return f"{value:.9e}"


def weights(model):
    inputs = ("a.x a.y a.z a.w fa.x fa.y b.x b.y b.z b.w fb.x fb.y sep change distanceToSource").split()
    if len(model["out"]) == 4:
        inputs = [inputs[i] for i in COLUMNS]
    lines = ["float sideScore(float4 a, float2 fa, float4 b, float2 fb, float sep,"
             " float change, float distanceToSource) {",
             f"    float score = {scalar(model['bias'][0])};"]
    for start in range(0, len(model["out"]), 4):
        def vector(values):
            values = values[start:start+4]
            return "float4(" + ", ".join(map(scalar, values)) + ")"

        lines.append("    { float4 h = " + vector(model["b"]) + ";")
        for key, row in zip(inputs, model["w"]):
            lines.append(f"      h += {key} * {vector(row)};")
        lines.append("      score += dot(max(h, 0), " + vector(model["out"]) + "); }")
    return "\n".join(lines + ["    return score;", "}"])


def inject(source, variant, model=None):
    def replace(text, marker, replacement):
        if text.count(marker) != 1:
            raise ValueError(f"Expected exactly one shader marker: {marker}")
        return text.replace(marker, replacement)

    if variant in ("bias", "soft"):
        # No additional texture reads or candidate lifetime. Even at the midpoint
        # the maximum correction stays below 0.5, preserving nonnegative weights.
        marker = "    float bias = 0.175 *"
        scale = "0.235" if variant == "bias" else "0.115"
        return replace(source, marker, f"""#if defined(FX_HALF_FLOW) && defined(FX_PERFORMANCE)
    const float scaleBias = {scale};
#else
    const float scaleBias = 0.175;
#endif
    float bias = scaleBias *""")
    body = Path(__file__).with_name("side.hlsl").read_text(encoding="utf8")
    if variant in ("ml", "tiny"):
        body = replace(body, "// WEIGHTS", weights(model))
    elif variant != "rule":
        raise ValueError(variant)
    prefix = "#if defined(FX_HALF_FLOW) && defined(FX_PERFORMANCE) && defined(FX_FLOW_ONLY)\n"
    prefix += f"#define FX_SIDE 1\n#define FX_SIDE_{variant.upper()} 1\n#endif\n"
    if variant == "tiny":
        prefix += "#ifdef FX_SIDE_TINY\n#define FX_SIDE_ML 1\n#endif\n"
    source = replace(source, "struct Candidate {", """struct Candidate {
#ifdef FX_SIDE
    float3 unrepaired;
    float matchError;
    float2 velocity;
    float unclampedMiss;
#endif""")
    source = replace(source, "    c.rgb = colorAt(samplePos, reverse);", """    c.rgb = colorAt(samplePos, reverse);
#ifdef FX_SIDE
    c.unrepaired = c.rgb;
    c.velocity = initial;
    c.unclampedMiss = miss;
    c.matchError = 0;
#endif""")
    marker = "    float mismatch = difference(a.rgb, b.rgb);"
    source = replace(source, marker, marker + """
#ifdef FX_SIDE
    a.matchError = difference(a.rgb, fromA);
    b.matchError = difference(b.rgb, fromB);
#endif""")
    marker = "float hiddenScore(float4 h, int k) {"
    source = replace(source, marker, "#ifdef FX_SIDE\n" + body + "\n#endif\n" + marker)
    marker = "    rgb = lerp(rgb, raw, fallback);"
    source = replace(source, marker, marker + """
#ifdef FX_SIDE
    rgb = chooseSide(a, b, rgb, PHASE);
#endif""")
    return prefix + source


def build(folder, variant):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], root)
        if variant != "base":
            shader = root / "frayxel/midpoint.hlsl"
            model = None
            if variant == "ml":
                model = load(folder / "side.npz", 15)
            if variant == "tiny":
                model = load(folder / "tiny.npz", len(COLUMNS), width=4)
            shader.write_text(inject(shader.read_text(encoding="utf8"), variant, model), encoding="utf8")
            shutil.copy2(shader, folder / f"{variant}.hlsl")
        dest = root / "build"
        subprocess.run(["cmake", "-S", root, "-B", dest, "-A", "x64", "-DBUILD_TESTING=OFF"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_gpu", "--parallel", "3"], check=True)
        shutil.copy2(dest / "Release/frayxel_gpu.dll", folder / f"{variant}.dll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("variants", choices=("base", "rule", "ml", "bias", "soft", "tiny"), nargs="+")
    args = parser.parse_args()
    for name in args.variants:
        build(args.folder.resolve(), name)
