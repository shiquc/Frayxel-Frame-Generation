"""Build isolated D3D11 probes for alternative intermediate pyramid searches."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit


HERE = Path(__file__).resolve().parent
NAMES = ("base", "choose", "guard", "adaptive")


def specialize(source, name):
    if name == "base":
        return source
    if name not in NAMES:
        raise ValueError(name)
    # Leave the coarse, sparse and final refinement shaders alone. The generic
    # estimate pass can also be the first pass when gathering model samples.
    marker = "    int radius = coarsest ? 4 : (max(size.x, size.y) > 400 ? 1 : 2);"
    code = (HERE / "search.hlsl").read_text(encoding="utf8")
    code = edit(code, "FX_GUARD", "false" if name == "choose" else "true")
    if name == "adaptive":
        # Apply the same sparse footprint to zero, local and propagated trials.
        # Preserve normalization and never thin the initial coarse search.
        source = edit(source, "bool sparse = max(size.x, size.y) > 400;",
                      "bool sparse = max(size.x, size.y) > (coarsest ? 400 : 200);")
        source = edit(source, "if (max(size.x, size.y) > 400) cost *= 25.0 / 13.0;",
                      "if (max(size.x, size.y) > (coarsest ? 400 : 200)) cost *= 25.0 / 13.0;")
    source = edit(source, marker, marker + "\n#ifndef FX_FLOW_COARSE\n" + code.rstrip() + "\n#endif")
    cost = "            float trial = patchCost(p, d, reverse, spacing) + strength * length(d - prior);"
    end = "\n#if defined(FX_FLOW_COARSE) || defined(FX_PROBE_BLEND)"
    return edit(source, cost + end, f"""#if defined(FX_FLOW_COARSE) || defined(FX_SPARSE_GRID)
{cost}
#else
            float distanceToPrior = length(d - prior);
            float penalty = useParent ? 0.035 * min(distanceToPrior, 4) : strength * distanceToPrior;
            float trial = patchCost(p, d, reverse, spacing) + penalty;
#endif{end}""")


def build(output, names, runtime=False, transform=specialize, prepare_variant=None):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as folder:
        src = Path(folder)
        prepare(HERE.parents[1], src)
        shader = src / "frayxel/midpoint.hlsl"
        original = shader.read_text(encoding="utf8")
        dest = src / "build"
        for name in names:
            if prepare_variant:
                prepare_variant(src, name)
            if name != "base":
                shader.write_text(transform(original, name), encoding="utf8")
            else:
                shutil.copy2(HERE.parents[1] / "frayxel/midpoint.hlsl", shader)
            # Keep the dev13 baseline for historical comparisons, including legacy wide search.
            subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=ON",
                            "-DFRAYXEL_AUTO_PAN=OFF"], check=True)
            subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                            "frayxel_flow_probe", "--parallel", "4"], check=True)
            shutil.copy2(dest / "Release/frayxel_flow_probe.dll", output / f"{name}.dll")
            shutil.copy2(shader, output / f"{name}.hlsl")
            if runtime:
                subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                                "frayxel_rt_test", "frayxel_texture_test", "--parallel", "4"], check=True)
                subprocess.run(["ctest", "--test-dir", dest, "-C", "Release", "--output-on-failure",
                                "--no-tests=error"], check=True)
                target = output / "runtime" / name
                target.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest / "Release/frayxel_gpu.dll", target / "frayxel_gpu.dll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("names", choices=NAMES, nargs="+")
    parser.add_argument("--runtime", action="store_true", help="Test and export standalone D3D11 DLLs")
    args = parser.parse_args()
    build(args.output.resolve(), args.names, args.runtime)
