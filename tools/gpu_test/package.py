"""Developer-only packager. The portable test has no Python dependency."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from experiments.coverage.build import prepare
from experiments.fusion081.build import precise_pair, tiled

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "Frayxel-GPU-Test-075-v1-win64"
DIAG = "Frayxel-GPU-Diagnose-075-v1-win64"
PRECISE = "Frayxel-GPU-Precise-075-v1-win64"


def diagnostic(work, precise=False):
    """Match the exact DLLs used by the original portable v1 report."""
    title = PRECISE if precise else DIAG
    app = "Frayxel-GPU-Precise" if precise else "Frayxel-GPU-Diagnose"
    guide = "precise.txt" if precise else "diagnose.txt"
    build = work / "launcher"
    subprocess.run(["cmake", "-S", HERE, "-B", build, "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", build, "--config", "Release",
                    "--target", app], check=True)
    hashes = {
        "baseline.dll": "0781e7760116cc876be417acef9f9d74aecba2f402385aeb428ad499139ca9a1",
        "tile.dll": "b15bbef40262fecfa592bcc7c8138d374b7f4c2c87d0c47bbb928960c3f98953",
    }
    files = {app + ".exe": (build / "Release" / (app + ".exe")).read_bytes(),
             "LICENSE.txt": (ROOT / "LICENSE").read_bytes(),
             "使用说明.txt": (HERE / guide).read_text(encoding="utf8").replace(
                 "\n", "\r\n").encode("utf-8-sig")}
    with ZipFile(HERE / "dist" / (NAME + ".zip")) as old:
        for name, expected in hashes.items():
            data = old.read(f"{NAME}/engine/{name}")
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Original v1 engine changed: {name}")
            files["engine/" + name] = data
    if precise:
        for name in ("precise.dll", "tile_precise.dll"):
            files["engine/" + name] = (work / name).read_bytes()
    out = work / (title + ".zip")
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(title + "/" + name, data)
    with ZipFile(out) as z:
        if z.testzip() is not None:
            raise ValueError("Failed to verify archive")
    print(out, hashlib.sha256(out.read_bytes()).hexdigest())


def engines(work, precise=False):
    with TemporaryDirectory(dir=work) as tmp:
        src = Path(tmp)
        prepare(ROOT, src)
        shader = src / "frayxel/midpoint.hlsl"
        if precise:
            shader.write_bytes(precise_pair(shader.read_text(encoding="utf8")).encode())
        names = ("precise", "tile_precise") if precise else ("baseline", "tile")
        for name in names:
            if name == names[1]:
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
    choice.add_argument("--diagnose", action="store_true")
    choice.add_argument("--precise", action="store_true")
    args = p.parse_args()
    work = args.work.resolve()
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external scratch directory")
    work.mkdir(exist_ok=True, parents=True)
    if args.precise:
        engines(work, precise=True)
        diagnostic(work, precise=True)
    elif args.diagnose:
        diagnostic(work)
    else:
        if not args.reuse_engines:
            engines(work)
        if not args.engines_only:
            package(work)
