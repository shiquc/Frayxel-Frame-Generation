"""Probe one camera candidate in the existing final D3D11 search."""
import argparse
from pathlib import Path

from experiments.flow12.build import edit
from experiments.flow14.build import build
from experiments.flow15 import build as turn


def prepare_variant(src, name):
    path = src / "native/gpu.cpp"
    original = (Path(__file__).resolve().parents[2] / "native/gpu.cpp").read_text(encoding="utf8")
    gpu = turn.camera_context(original, fit_in_fuse=False)
    gpu = edit(gpu, "bool flowOnly, bool advance = false, bool training = false)",
               "bool flowOnly, bool advance = false, bool training = false, bool turn = false)")
    gpu = edit(gpu, "bool training = false) {", "bool training = false, bool turn = false) {")
    gpu = edit(gpu, "flowOnly, training);", "flowOnly, training, turn);")
    gpu = edit(gpu, "gpu.estimateFlow(a, b, weights == nullptr);",
               "gpu.estimateFlow(a, b, weights == nullptr, false, multiplier == 3);")
    gpu = edit(gpu, "weights == nullptr, advance);", "weights == nullptr, advance, false, multiplier == 3);")
    # The detector borrows t0 and the camera fit borrows t1 during estimation.
    gpu = edit(gpu, "if (detectCut) ctx->CSSetShaderResources(0, 1, images);",
               "if (detectCut) ctx->CSSetShaderResources(0, 2, images);")
    marker = "            const bool firstFlow = !coarse && flowOnly;"
    gpu = edit(gpu, marker, """
            if (turn && detectCut && coarse && large && &*it == &frames->levels[first]) {
                Settings fit{full.width, full.height, UINT(first), 2, {}};
                run(detectCut.Get(), fit, 1, 1, nullptr, coarse, 0, yaw.uav.Get());
                ctx->CSSetShaderResources(1, 1, yaw.srv.GetAddressOf());
                settings.passValue = 1;
            }
""" + marker)
    gpu = edit(gpu, "multiplier == 3 ? yaw.srv.Get() : nullptr,",
               "multiplier == 3 && std::max(settings.width, settings.height) > (first ? 800u : 400u) "
               "&& frames->levels.size() > first+1 ? yaw.srv.Get() : nullptr,")
    path.write_text(gpu, encoding="utf8")


def specialize(source, name):
    if name not in ("edge", "grid", "guard"):
        raise ValueError(name)
    if name == "grid":
        # Keep the production composer intact to measure the grid fix alone.
        source, _ = turn.add_camera_fit(source)
    else:
        source = turn.specialize(source, "reuse")
    if name == "guard":
        # Similar speed alone is not enough: an independent translating
        # object lacks the signed acceleration of a turning background.
        source = edit(source, "    return p + trust * offset;", """
    float2 drift = motion(p, false) + motion(p, true);
    float2 expectedDrift = 9 * offset;
    float support = dot(drift, expectedDrift) / max(1, dot(expectedDrift, expectedDrift));
    trust *= saturate(2 * support - 0.5);
    return p + trust * offset;""")
    # Fit from the more reliable middle half of the preceding level.
    source = edit(source, "float2 uv = (p + 0.5) / 16.0;\n    float2 r =",
                  "float2 uv = 0.5 + ((p + 0.5) / 16.0 - 0.5) * float2(0.5, 0.8);\n    float2 r =")
    source = edit(source, "float4 field = vectors.SampleLevel(linearClamp, uv, 0);",
                  """uint gw, gh;
    vectors.GetDimensions(gw,gh);
    float2 coord = uv * size / (float2(gw,gh) * (coarsest ? 16 : 8));
    float4 field = 2 * vectors.SampleLevel(linearClamp, coord, 0);""")
    source = edit(source, "0.12 * speed", "0.08 * speed")
    marker = "    return best;\n}\n#undef TRACK_RUNNER"
    edge = Path(__file__).with_name("edge.hlsl").read_text(encoding="utf8")
    return edit(source, marker, edge.rstrip() + "\n" + marker)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime", action="store_true")
    parser.add_argument("--names", nargs="+", choices=("edge", "grid", "guard"), default=["grid"])
    args = parser.parse_args()
    build(args.output.resolve(), args.names, args.runtime, specialize, prepare_variant)
