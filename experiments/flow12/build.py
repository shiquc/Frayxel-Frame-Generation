"""Experimental last-level matching. Never alters the SDK source tree."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare


def edit(source, marker, replacement):
    if source.count(marker) != 1:
        raise ValueError(f"Check shader injection point {marker}")
    return source.replace(marker, replacement)


def specialize(source, name):
    # The HalfRefine pass is dedicated to the last large half-resolution grid.
    # Preserve the standard version, including its five extra patch evaluations.
    source = edit(source, "#ifdef FX_HALF_REFINE", """#if defined(FX_HALF_REFINE) && !defined(FX_PERFORMANCE)""")
    source = "#if defined(FX_HALF_REFINE) && defined(FX_PERFORMANCE)\n#define FX_LAST 1\n#endif\n"+source
    if name == "reuse":
        marker = "float2 patchCosts(float2 center, float2 delta, float spacing) {"
        source = edit(source, marker, f"""#ifdef FX_LAST
// Both directions use the same 13 coordinates and spacing on this pass.
static float2 central[13];
void cacheCenter(float2 center) {{
    [unroll] for (int y = -2; y <= 2; ++y) {{
        [unroll] for (int x = -2; x <= 2; ++x) {{
            if ((x + y) & 1) continue;
            float2 p = center + float2(x, y) * 1.85 + 0.5;
            central[((y+2)*5+x+2)/2] = luma.SampleLevel(linearClamp, p / size, 0);
        }}
    }}
}}
#endif
{marker}""")
        marker = "            float2 a = luma.SampleLevel(linearClamp, p / size, 0);"
        source = edit(source, marker, f"""#ifdef FX_LAST
            float2 a = central[((y+2)*5+x+2)/2];
#else
{marker}
#endif""")
        marker = "    float4 prior = 0;"
        return edit(source, marker, f"""#ifdef FX_LAST
    cacheCenter(p);
#endif
{marker}""")
    span = "        float span = max(size.x, size.y) > 400 && cost > 1.0 ? 4.0 : 3.0;"
    if name == "near":
        # Sample actual vector centers. Do not mix four motions in a propagated candidate.
        return edit(source, span, f"""#ifdef FX_LAST
        float span = cost > 1.0 ? 4.0 : 2.0;
#else
{span}
#endif""")
    if name == "compact":
        marker = "    float strength = lerp(0.003, 0.12, saturate(length(prior)));"
        return edit(source, marker, f"""#ifdef FX_LAST
    spacing = 1.25;
#endif
{marker}""")
    if name in ("fraction", "stable", "cross"):
        marker = "    float staticCost = cost;\n#endif"
        source = edit(source, marker, f"""{marker}
#ifdef FX_LAST
    float4 sides = 0;
    float middle = 0;
#endif""")
        marker = "            float trial = patchCost(p, d, reverse, spacing) + strength * length(d - prior);\n#if defined(FX_FLOW_COARSE)"
        source = edit(source, marker, """            float local = patchCost(p, d, reverse, spacing);
#ifdef FX_LAST
            if (y == 0) {
                if (x == 0) middle = local;
                else if (x < 0) sides.x = local;
                else sides.z = local;
            }
            if (x == 0 && y != 0) {
                if (y < 0) sides.y = local;
                else sides.w = local;
            }
#endif
            float trial = local + strength * length(d - prior);
#if defined(FX_FLOW_COARSE)""")
        marker = "#if defined(FX_HALF_REFINE) && !defined(FX_PERFORMANCE)"
        source = edit(source, marker, f"""#ifdef FX_LAST
    // Estimate a subpixel minimum from the four already visited axial samples.
    // Only adjust a nonzero central winner with a local minimum on that axis.
    if (all(best == base) && any(base != 0)) {{
        float2 curvature = sides.xy + sides.zw - 2 * middle;
        float2 shift = 0.5 * (sides.xy - sides.zw) / max(curvature, 0.001);
        best += (min(sides.xy, sides.zw) > middle) ? clamp(shift, -0.5, 0.5) : 0;
    }}
#endif
{marker}""")
        if name != "fraction":
            # A perfect integer match should stay still, and a flat error
            # surface should not drive a large subpixel correction.
            source = edit(source, "        best += (min(sides.xy, sides.zw) > middle) ? clamp(shift, -0.5, 0.5) : 0;",
                          """        float2 room = min(sides.xy, sides.zw) - middle;
        float2 trust = saturate(room / max(middle, 0.001)) * saturate(8 * middle);
        best += trust * clamp(shift, -0.5, 0.5);""")
        if name == "cross":
            source = edit(source, "            float local = patchCost(p, d, reverse, spacing);",
                          """#ifdef FX_LAST
            if (x != 0 && y != 0) continue;
#endif
            float local = patchCost(p, d, reverse, spacing);""")
        return source
    raise ValueError(name)


def build(output, name):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as folder:
        src = Path(folder)
        prepare(Path(__file__).resolve().parents[2], src)
        shader = src / "frayxel/midpoint.hlsl"
        if name != "base":
            gpu = src / "native/gpu.cpp"
            marker = "if (context->bundle == &fxshader::standard)"
            gpu.write_text(edit(gpu.read_text(encoding="utf8"), marker, "if (context->bundle)"), encoding="utf8")
            shader.write_text(specialize(shader.read_text(encoding="utf8"), name), encoding="utf8")
            shutil.copy2(shader, output / f"{name}.hlsl")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_flow_probe", "--parallel", "3"], check=True)
        for suffix, source in (("", "frayxel_gpu"), ("-probe", "frayxel_flow_probe")):
            shutil.copy2(dest / f"Release/{source}.dll", output / f"{name}{suffix}.dll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("variants", choices=("base", "near", "compact", "fraction", "stable", "cross", "reuse"), nargs="+")
    args = parser.parse_args()
    for name in args.variants:
        build(args.folder.resolve(), name)
