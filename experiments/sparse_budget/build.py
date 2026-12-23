"""Build final-grid alternatives and an untimed cost probe outside the SDK."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

ROOT = Path(__file__).resolve().parents[2]


def specialize(src, name):
    early = "    [branch] if (cost == 0) return best;"
    simple = "cost <= 18.0/255.0 && dot(prior, prior) < 0.25"
    if name in ("skip", "both"):
        src = edit(src, early, early + """
#ifdef FX_FINE_GRID
    [branch] if (""" + simple + """) return best;
#endif""")
    # The probe repurposes the *last* grid. Its composed output is discarded.
    if name == "probe":
        src = edit(src, early, """
#ifdef FX_FINE_GRID
    if (cost == 0) return 0;
    bool cheap = """ + simple + """;
#else
""" + early + """
#endif""")
    marker = "#else\n#ifdef FX_SPARSE_GRID\n    const int radius = 1;"
    hard = "cost > 0.55"
    if name == "probe":
        src = edit(src, marker, "    return float2(cost, cheap ? 1 : (" + hard +
                   " ? 3 : 2));\n" + marker)
    if name in ("extra", "both"):
        src = edit(src, marker, """
    [branch] if (""" + hard + """) {
        [loop] for (int k = 0; k < 4; ++k) {
            float2 d = base + float2((k & 1) ? 1 : -1, (k & 2) ? 1 : -1);
            float t = patchCost(p, d, reverse, spacing) + strength * length(d - prior);
            if (t < cost) { cost = t; best = d; }
        }
    }
""" + marker)
    return src


def build(work, name):
    with TemporaryDirectory(dir=work) as tmp:
        src = Path(tmp)
        prepare(ROOT, src)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_bytes(specialize(shader.read_text(encoding="utf8"), name).encode())
        dest = src / "build"
        probe = name == "probe"
        target = "frayxel_flow_probe" if probe else "frayxel_gpu"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=" + ("ON" if probe else "OFF")],
                       check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target", target],
                       check=True)
        shutil.copy2(dest / f"Release/{target}.dll", work / f"{name}.dll")
        shutil.copy2(shader, work / f"{name}.hlsl")


if __name__ == "__main__":
    work, release = (Path(p).resolve() for p in sys.argv[1:])
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external build folder")
    work.mkdir(parents=True, exist_ok=True)
    if (release / "midpoint.hlsl").read_text(encoding="utf8") != (
            ROOT / "frayxel/midpoint.hlsl").read_text(encoding="utf8"):
        raise ValueError("Reference shader mismatch")
    shutil.copy2(release / "frayxel_gpu.dll", work / "base.dll")
    shutil.copy2(release / "midpoint.hlsl", work / "base.hlsl")
    with ProcessPoolExecutor(2) as pool:
        jobs = [pool.submit(build, work, k) for k in ("probe", "both", "skip", "extra")]
        for job in jobs:
            job.result()
