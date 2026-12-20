"""Build a single D3D11 SDR composition experiment from a temporary source copy."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit


def candidate(src):
    code = Path(__file__).with_name("validate.hlsl").read_text(encoding="utf8")
    anchor = "    rgb = lerp(rgb, raw, fallback);"
    return edit(src, anchor, anchor + "\n" + code)


def build(folder, release):
    root = Path(__file__).resolve().parents[2]
    if root in (folder, *folder.parents):
        raise ValueError("Use an external directory")
    folder.mkdir(parents=True, exist_ok=True)
    original = (root / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
    if (release / "midpoint.hlsl").read_text(encoding="utf8") != original:
        raise ValueError("Rebuild the v0.7.5 reference")
    shutil.copy2(release / "frayxel_gpu.dll", folder / "base.dll")
    shutil.copy2(release / "midpoint.hlsl", folder / "base.hlsl")
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(root, src)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_bytes(candidate(original).encode())
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=OFF"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release",
                        "--target", "frayxel_gpu"], check=True)
        shutil.copy2(dest / "Release/frayxel_gpu.dll", folder / "trial.dll")
        shutil.copy2(shader, folder / "trial.hlsl")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("release", type=Path)
    args = p.parse_args()
    build(args.folder.resolve(), args.release.resolve())
