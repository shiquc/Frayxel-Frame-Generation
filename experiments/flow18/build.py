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
    # Reproduce dev18's original tie rule using the archived group shader.
    start = source.index("#ifdef FX_GUARDED_PAN\n// At most")
    end = source.index("#else\n#ifdef FX_PAIRED_COARSE", start)
    code = Path(__file__).with_name("vote.hlsl").read_text(encoding="utf8")
    code = edit(code, "MIN_SUPPORT", "5u" if name == "vote" else "10u")
    entry = """#ifdef FX_GUARDED_PAN
""" + code + """
[numthreads(4,4,1)]
void estimate(uint2 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    float4 choice = supportedMotion(id, lane);
    if (all(id < (size + 3) / 4)) nextVectors[id] = choice;
}
"""
    return "#define FX_PAN_SUPPORT 5u\n" + source[:start] + entry + source[end:]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--names", nargs="+", choices=("vote", "strict"), default=["vote"])
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    build(args.output.resolve(), args.names, args.runtime, specialize)
