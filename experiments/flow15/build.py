"""Compile isolated 3x turn experiments without modifying the SDK."""

import argparse
from pathlib import Path

from experiments.flow12.build import edit
from experiments.flow14 import build as builder


def camera_context(original, *, fit_in_fuse):
    original = edit(original, "    Texture cut;", "    Texture cut, yaw;")
    init = "            cut = Texture(device.Get(), 1, 1, DXGI_FORMAT_R16G16_FLOAT, readWrite);"
    original = edit(original, init, init + "\n" + init.replace("cut =", "yaw ="))
    if fit_in_fuse:
        marker = "        const bool paired = bundle && multiplier > 2 && outputs[0] && outputs[multiplier-2];"
        original = edit(original, marker, marker + """
        if (detectCut && multiplier == 3) {
            Settings fit{settings.width, settings.height, UINT(first), 2, {}};
            run(detectCut.Get(), fit, 1, 1, nullptr, frames->levels[first].flow.srv.Get(), 0, yaw.uav.Get());
        }""")
    return edit(original, "nullptr, frames->levels[first].flow.srv.Get(), 2, outputs[i-1]);",
                "multiplier == 3 ? yaw.srv.Get() : nullptr, frames->levels[first].flow.srv.Get(), 2, outputs[i-1]);")


def prepare_variant(src, name):
    gpu = src / "native/gpu.cpp"
    original = (Path(__file__).resolve().parents[2] / "native/gpu.cpp").read_text(encoding="utf8")
    if name in ("yaw", "reuse"):
        original = camera_context(original, fit_in_fuse=True)
    gpu.write_text(original, encoding="utf8")


def add_camera_fit(source):
    fit, origin = Path(__file__).with_name("yaw.hlsl").read_text(encoding="utf8").split("float2 turnOrigin")
    source = edit(source, "groupshared int cutBins[16];", fit + "groupshared int cutBins[16];")
    dispatch = "void detectCut(uint2 p : SV_GroupThreadID, uint lane : SV_GroupIndex) {"
    source = edit(source, dispatch, dispatch + "\n    if (passValue == 2) { fitYaw(p, lane); return; }")
    return source, "float2 turnOrigin" + origin


def specialize(source, name):
    if name == "base":
        return source
    if name == "adaptive":
        return builder.specialize(source, name)
    if name not in ("arc", "yaw", "reuse"):
        raise ValueError(name)
    # The flow at a fixed screen position in the two directions approximates
    # the second difference of a smoothly rotating camera's projected point.
    marker = "float2 candidates(uint2 p, out Candidate a, out Candidate b, out float3 raw) {"
    code = """
float2 turnOrigin(float2 p) {
#if defined(FX_TIMED) && defined(FX_FLOW_ONLY)
    if (weights[30].y > 0.3 && weights[30].y < 0.7) {
        float2 a = motion(p, false), b = motion(p, true);
        float2 drift = a + b;
        float speed = abs(a.x - b.x) * 0.5;
        float trust = saturate((speed - 12) / 12) *
                      saturate(2 - (abs(drift.x) + abs(drift.y)) / max(2, speed * 0.16));
        return p + drift * (trust / 9);
    }
#endif
    return p;
}

"""
    if name in ("yaw", "reuse"):
        source, code = add_camera_fit(source)
        if name == "reuse":
            # Reuse the flow at the original pixel for the first guess, then
            # iterate against the corrected target as before.
            source = edit(source, "Candidate warp(float2 p, bool reverse)",
                          "Candidate warp(float2 p, float2 seed, bool reverse)")
            guess = "distanceToSource * motion(p, !reverse)"
            if source.count(guess) != 2:
                raise ValueError("Check the full and half flow initial guesses")
            source = source.replace(guess, "distanceToSource * motion(seed, !reverse)")
    source = edit(source, marker, code + marker.replace("uint2 p,", "uint2 p, float2 origin,"))
    args = "origin, p" if name == "reuse" else "origin"
    for side, axis in (("a", "x"), ("b", "y")):
        source = edit(source, f"    {side} = warp(p,", f"    {side} = warp({args},")
        source = edit(source, f"PHASE.{axis} * ({side}.opposite - id)",
                      f"PHASE.{axis} * ({side}.opposite - origin)")
    source = edit(source, "    float2 residual = candidates(id, a, b, raw);",
                  "    float2 origin = turnOrigin(id);\n    float2 residual = candidates(id, origin, a, b, raw);")
    return edit(source, "candidates(p, a, b, raw);", "candidates(p, p, a, b, raw);")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("names", choices=("base", "adaptive", "arc", "yaw", "reuse"), nargs="+")
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    builder.build(args.output.resolve(), args.names, args.runtime, specialize, prepare_variant)
