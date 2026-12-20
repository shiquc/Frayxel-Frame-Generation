"""Pack a diagnostic RGB stream instead of display colors in an isolated D3D11 build."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit


def specialize(source):
    # Only the packed RGB standard SDR output is consumed by evaluate.py.
    marker = "    rgb = lerp(rgb, raw, fallback);"
    source = edit(source, marker, marker + """
#if defined(FX_STANDARD_FLOW) && defined(FX_PACK_RGB)
    // R: target miss / round trip. G: color disagreement along the two
    // trajectories. B: baseline frame difference without compensation.
    float cycle = 0.5 * (a.f0.y + b.f0.y);
    float geo = saturate(0.25 * max(miss, cycle));
    float photo = max(a.f1.y, 0.5 * (residual.x + residual.y));
    rgb = float3(geo, photo, a.f1.z);
#endif""")
    cut = "        float4 endpoint = float4(PHASE.x <= 0.5 ? imageA[id].rgb : imageB[id].rgb, 1);"
    return edit(source, cut, """#if defined(FX_STANDARD_FLOW) && defined(FX_PACK_RGB)
        float4 endpoint = float4(0, 0, 0, 1);
#else
""" + cut + """
#endif""")


def alternate(source):
    marker = "    rgb = lerp(rgb, raw, fallback);"
    code = Path(__file__).with_name("alternate.hlsl").read_text(encoding="utf8")
    return edit(source, marker, marker + "\n" + code)


def build(folder, release, name):
    root = Path(__file__).resolve().parents[2]
    if root in (folder, *folder.parents):
        raise ValueError("Use a scratch directory outside the repository")
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(release / "frayxel_flow_probe.dll", folder / "base.dll")
    shutil.copy2(release / "midpoint.hlsl", folder / "base.hlsl")
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(root, src)
        shader = src / "frayxel/midpoint.hlsl"
        current = shader.read_text(encoding="utf8")
        if current != (folder / "base.hlsl").read_text(encoding="utf8"):
            raise ValueError("Rebuild the matching D3D11 assets and flow probe")
        transform = specialize if name == "confidence" else alternate
        shader.write_bytes(transform(current).encode())
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_flow_probe", "--parallel", "4"], check=True)
        shutil.copy2(shader, folder / f"{name}.hlsl")
        shutil.copy2(dest / "Release/frayxel_flow_probe.dll", folder / f"{name}.dll")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("release", type=Path)
    p.add_argument("--name", choices=["confidence", "alternate"], default="confidence")
    args = p.parse_args()
    build(args.folder.resolve(), args.release.resolve(), args.name)
