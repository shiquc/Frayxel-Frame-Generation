"""Require group support before accepting a long-range motion match."""
import argparse
from pathlib import Path

from experiments.flow12.build import edit
from experiments.flow14.build import build
from experiments.flow17 import build as wide


def specialize(source, name):
    if name not in ("vote", "strict"):
        raise ValueError(name)
    source = wide.specialize(source, "relative")
    marker = "float4 pairedCoarse(float2 p) {"
    source = edit(source, marker, """#if defined(FX_WIDE_MOTION) && defined(FX_AUTO_CUT)
float4 pairedCoarse(float2 p, out float4 local) {
    local = 0;
#else
""" + marker + "\n#endif")
    source = edit(source, "#ifdef FX_WIDE_MOTION\n    // Rapid",
                  "#ifdef FX_WIDE_MOTION\n#ifdef FX_AUTO_CUT\n    local = best;\n#endif\n    // Rapid")
    code = Path(__file__).with_name("vote.hlsl").read_text(encoding="utf8")
    code = edit(code, "MIN_SUPPORT", "5u" if name == "vote" else "10u")
    marker = "#ifdef FX_PAIRED_COARSE\n[numthreads(4,4,1)]"
    entry = """#if defined(FX_WIDE_MOTION) && defined(FX_AUTO_CUT) && defined(FX_PAIRED_COARSE)
""" + code + """
[numthreads(4,4,1)]
void estimate(uint2 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    float4 choice = supportedMotion(id, lane);
    if (all(id < (size + 3) / 4)) nextVectors[id] = choice;
}
#else
"""
    source = edit(source, marker, entry + marker)
    end = "float difference(float3 a, float3 b) {"
    return edit(source, end, "#endif\n\n" + end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--names", nargs="+", choices=("vote", "strict"), default=["vote"])
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    build(args.output.resolve(), args.names, args.runtime, specialize)
