"""Build a standalone D3D11 HUD experiment from the normal dev19 configuration."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

NAMES = ("anchor", "endpoint", "strict", "ghost", "soft")


def suppress_ghosts(source, name):
    # Test whether one of the two warps sampled a fixed glyph at its source.
    # Use the other unblended candidate only when exactly one side is marked.
    hi, chroma, delta = ("0.875", "0.60", "0.004") if name == "ghost" else ("0.78", "0.45", "0.04")
    end = "    return c;\n}\n\n// At t=0.5"
    source = edit(source, end, f"""#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW)
    float hi = max(c.rgb.r,max(c.rgb.g,c.rgb.b));
    float lo = min(c.rgb.r,min(c.rgb.g,c.rgb.b));
    c.f0.x = 0;
    [branch] if (hi >= {hi} && hi-lo >= {chroma}) {{
        c.f0.x = difference(c.rgb, colorAt(samplePos,!reverse)) <= {delta};
    }}
#endif
""" + end)
    return edit(source, "    float2 residual = repairPair(a, b);", """    float3 clean = a.f0.x > 0 ? b.rgb : a.rgb;
    float2 residual = repairPair(a, b);
#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW)
    if (a.f0.x != b.f0.x) a.rgb = b.rgb = clean;
#endif""")


def specialize(source, name):
    if name not in NAMES:
        raise ValueError(name)
    if name in ("ghost", "soft"):
        return suppress_ghosts(specialize(source, "strict"), name)
    helper = Path(__file__).with_name(("endpoint" if name == "strict" else name) + ".hlsl").read_text(encoding="utf8")
    if name == "strict":
        helper = edit(helper, "delta <= 0.012", "delta <= 0.004")
        helper = edit(helper, "hi >= 0.78 && hi-lo >= 0.45", "hi >= 0.875 && hi-lo >= 0.60")
    start = "float2 candidates(uint2 p, out Candidate a, out Candidate b, out float3 raw) {"
    source = edit(source, start, "#ifdef FX_FLOW_ONLY\n" + helper + "\n#endif\n" + start)
    marker = "    [branch] if (nearWhite(left, right)) {"
    return edit(source, marker, """#ifdef FX_FLOW_ONLY
    [branch] if (colorStroke(int2(p), left, right, a.f1.z)) {
        a.rgb = b.rgb = raw;
    }
#endif
""" + marker)


def build(out, name):
    root = Path(__file__).resolve().parents[2]
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        src = Path(tmp)
        prepare(root, src)
        shader = src / "frayxel/midpoint.hlsl"
        baseline = (out / "dev19.hlsl").read_text(encoding="utf8")
        shader.write_text(specialize(baseline, name), encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=ON",
                        "-DFRAYXEL_AUTO_PAN=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_rt_test", "frayxel_texture_test", "--parallel", "4"], check=True)
        subprocess.run(["ctest", "--test-dir", dest, "-C", "Release", "--output-on-failure",
                        "--no-tests=error"], check=True)
        shutil.copy2(dest / "Release/frayxel_gpu.dll", out / (name + ".dll"))
        shutil.copy2(shader, out / (name + ".hlsl"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("name", choices=NAMES)
    args = parser.parse_args()
    build(args.out.resolve(), args.name)
