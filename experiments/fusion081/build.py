"""Build two D3D11 DLLs outside the checkout, changing only the paired SDR shader."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent


def tiled(shader):
    anchor = "void composeAt(uint2 id : SV_DispatchThreadID) {\n"
    return edit(shader, anchor, anchor + (HERE / "tile.hlsl").read_text(encoding="utf8"))


def build(folder):
    root = HERE.parents[1]
    if root in (folder, *folder.parents):
        raise ValueError("Choose an external scratch directory")
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(root, src)
        shader = src / "frayxel/midpoint.hlsl"
        dest = src / "build"
        for name in ("frayxel_gpu", "tile"):
            if name == "tile":
                shader.write_bytes(tiled(shader.read_text(encoding="utf8")).encode())
            subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=ON",
                            "-DFRAYXEL_AUTO_PAN=ON"], check=True)
            subprocess.run(["cmake", "--build", dest, "--config", "Release",
                            "--target", "frayxel_gpu"], check=True)
            shutil.copy2(dest / "Release/frayxel_gpu.dll", folder / f"{name}.dll")
            if name == "frayxel_gpu":
                shutil.copy2(dest / "Release/frayxel_gpu.lib", folder)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_rt_test", "frayxel_texture_test"], check=True)
        subprocess.run(["ctest", "--test-dir", dest, "-C", "Release", "--output-on-failure",
                        "--no-tests=error"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder.resolve())
