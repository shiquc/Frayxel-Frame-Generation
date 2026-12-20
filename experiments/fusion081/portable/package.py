"""Developer-only packager. The portable test has no Python dependency."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from experiments.coverage.build import prepare
from experiments.fusion081.build import tiled

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NAME = "Frayxel-GPU-Test-075-v1-win64"


def engines(work):
    with TemporaryDirectory(dir=work) as tmp:
        src = Path(tmp)
        prepare(ROOT, src)
        shader = src / "frayxel/midpoint.hlsl"
        for name in ("baseline", "tile"):
            if name == "tile":
                shader.write_bytes(tiled(shader.read_text(encoding="utf8")).encode())
            build = src / name
            subprocess.run(["cmake", "-S", src, "-B", build, "-A", "x64", "-DBUILD_TESTING=OFF",
                            "-DFRAYXEL_AUTO_PAN=ON", "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded"], check=True)
            subprocess.run(["cmake", "--build", build, "--config", "Release",
                            "--target", "frayxel_gpu"], check=True)
            shutil.copy2(build / "Release/frayxel_gpu.dll", work / f"{name}.dll")


def package(work):
    build = work / "launcher"
    subprocess.run(["cmake", "-S", HERE, "-B", build, "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", build, "--config", "Release"], check=True)
    entries = {"Frayxel-GPU-Test.exe": build / "Release/Frayxel-GPU-Test.exe",
               "engine/baseline.dll": work / "baseline.dll", "engine/tile.dll": work / "tile.dll",
               "LICENSE.txt": ROOT / "LICENSE", "使用说明.txt": HERE / "guide.txt"}
    output = work / (NAME + ".zip")
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as z:
        for name, src in entries.items():
            data = src.read_bytes()
            if name == "使用说明.txt":
                data = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8-sig")
            z.writestr(f"{NAME}/{name}", data)
            print(name, hashlib.sha256(data).hexdigest())
    print(output, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--engines-only", action="store_true")
    choice.add_argument("--reuse-engines", action="store_true")
    args = p.parse_args()
    work = args.work.resolve()
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external scratch directory")
    work.mkdir(exist_ok=True, parents=True)
    if not args.reuse_engines:
        engines(work)
    if not args.engines_only:
        package(work)
