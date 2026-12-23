"""Build independent D3D11 diagnostic DLLs without editing the SDK source tree."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def prepare(root, src):
    shutil.copy2(root / "CMakeLists.txt", src)
    for folder, patterns in (("frayxel", ("midpoint.hlsl", "balanced.hlsl", "*.json")), ("cmake", ("*.cmake*",)),
                             ("native", ("*.cpp", "*.h")), ("tests", ("*.cpp", "*.h"))):
        (src / folder).mkdir()
        for pattern in patterns:
            for path in (root / folder).glob(pattern):
                shutil.copy2(path, src / folder)


def build(output, names):
    output.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).resolve().parent
    with TemporaryDirectory(dir=output) as folder:
        src = Path(folder)
        prepare(here.parents[1], src)
        dest = src / "build"
        shader = src / "frayxel/midpoint.hlsl"
        original = shader.read_bytes()
        marker = b"    // At a silhouette the interpolated prior"
        if original.count(marker) != 1:
            raise RuntimeError("Check the intermediate motion search insertion point")
        for name in ("base", *names):
            if name != "base":
                extra = (here / f"{name}.hlsl").read_bytes()
                shader.write_bytes(original.replace(marker, extra + b"\n" + marker))
                shutil.copy2(shader, output / f"{name}-source.hlsl")
            subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=ON"], check=True)
            subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                            "frayxel_flow_probe", "--parallel", "4"], check=True)
            shutil.copy2(dest / "Release/frayxel_flow_probe.dll", output / f"{name}.dll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("names", nargs="+", choices=("parent", "axis", "verify"))
    args = parser.parse_args()
    build(args.output.resolve(), args.names)
