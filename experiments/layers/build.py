"""Isolated standard-preset D3D11 3x turn tests on the v0.7.1 pyramid."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit
from experiments.flow16 import build as turn

NAMES = ("grid", "split", "parent")


def specialize(source, name):
    if name not in NAMES:
        raise ValueError(name)
    if name == "parent":
        marker = "    // A thin moving surface can miss all four diagonal neighbours."
        return edit(source, marker, """#ifndef FX_PERFORMANCE
    // A blended fast prior can discard slow local motion on a small foreground.
    // Recheck the nearest unblended parent only on this intermediate level.
    [branch] if (!coarsest && longEdge > 200 && longEdge <= 400 &&
                 cost > 0.35 && abs(prior.x) > 6) {
        float4 cellFlow = atGrid(4 * floor((p + 0.5) / 8) + 1.5);
        float2 d = 2 * (reverse ? cellFlow.zw : cellFlow.xy);
        [branch] if (abs(d.x) + 4 < abs(prior.x)) {
            float trial = patchCost(p, d, reverse, spacing) + 0.12;
            if (trial < cost) {
                best = d;
                cost = trial;
            }
        }
    }
#endif
""" + marker)
    code = turn.specialize(source, "grid" if name == "grid" else "edge")
    code = edit(code, "#if defined(FX_AUTO_CUT) && (defined(FX_FINE_GRID) || defined(FX_SPARSE_GRID))",
                "#if defined(FX_AUTO_CUT) && defined(FX_FINE_GRID) && !defined(FX_PERFORMANCE)")
    if name == "grid":
        return code
    code = edit(code, "#if defined(FX_TIMED) && defined(FX_FLOW_ONLY) && defined(FX_AUTO_CUT)",
                "#if defined(FX_TIMED) && defined(FX_FLOW_ONLY) && defined(FX_AUTO_CUT) && !defined(FX_HALF_FLOW) && !defined(FX_PERFORMANCE)")
    code = edit(code, "    [branch] if (model.y == 0) return p;",
                "    [branch] if (model.x * model.y <= 0.0049 * size.x * size.x) return p;")
    start = code.index("    float2 local = (motion(p, false) - motion(p, true))")
    end = code.index("    return p + trust * offset;", start)
    return code[:start] + """    // At fixed screen coordinates the sum of the two vectors is close
    // to zero for a translating object, even if its speed matches the pan.
    // Require both velocity and local curvature to support the camera.
    float4 flow = atGrid(p);
    float2 velocityError = (flow.xy - flow.zw) * 0.5 - expected;
    float2 drift = flow.xy + flow.zw;
    float2 bend = (model.y / size.x) * r * (float2(2, 1) * model.x + 2 * curve.x);
    float energy = dot(bend, bend);
    float2 residual = drift - bend;
    float trust = saturate(2 - dot(velocityError, velocityError) / 6.25);
    trust *= saturate(2 - 5 * dot(residual, residual) / max(energy, 1));
    trust *= saturate((energy - 1) * 0.5);
    float2 offset = bend / 9;
""" + code[end:]


def prepare_variant(src, name):
    turn.prepare_variant(src, name)
    path = src / "native/gpu.cpp"
    code = path.read_text(encoding="utf8")
    code = edit(code, "if (turn && detectCut && coarse && large && &*it == &frames->levels[first])",
                "if (turn && detectCut && !first && fine && bundle == &fxshader::standard)")
    code = edit(code, "multiplier == 3 && std::max(settings.width, settings.height)",
                "multiplier == 3 && !first && bundle == &fxshader::standard && std::max(settings.width, settings.height)")
    path.write_text(code, encoding="utf8")


def build(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], src)
        if name != "parent":
            prepare_variant(src, name)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_text(specialize(shader.read_text(encoding="utf8"), name), encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_flow_probe", "--parallel", "3"], check=True)
        shutil.copy2(shader, folder / (name + ".hlsl"))
        shutil.copy2(dest / "Release/frayxel_flow_probe.dll", folder / (name + ".dll"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("name", choices=NAMES)
    args = p.parse_args()
    build(args.folder.resolve(), args.name)
