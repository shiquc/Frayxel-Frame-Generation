"""Build and package the D3D11 HDR display test with the static MSVC runtime."""
import argparse
import hashlib
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "Frayxel-HDR-Test-075-v1-win64"


def build(src, dest, target, *options):
    subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", *options], check=True)
    subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target", target], check=True)


def package(work):
    if ROOT == work or ROOT in work.parents:
        raise ValueError("Build outside the repository")
    if "project(Frayxel VERSION 0.7.5 " not in (ROOT / "CMakeLists.txt").read_text(encoding="utf8"):
        raise ValueError("Use the matching v0.7.5 sources for this test")
    work.mkdir(parents=True, exist_ok=True)
    build(ROOT, work / "engine", "frayxel_gpu", "-DFRAYXEL_AUTO_PAN=ON",
          "-DBUILD_TESTING=OFF", "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded")
    build(HERE, work / "app", "Frayxel-HDR-Test")
    files = {
        "Frayxel-HDR-Test.exe": work / "app/Release/Frayxel-HDR-Test.exe",
        "engine/frayxel_gpu.dll": work / "engine/Release/frayxel_gpu.dll",
        "LICENSE.txt": ROOT / "LICENSE",
        "使用说明.txt": HERE / "guide.txt",
    }
    archive = work / (NAME + ".zip")
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for name, source in files.items():
            data = source.read_bytes()
            if source.name == "guide.txt":
                data = source.read_text(encoding="utf-8-sig").replace("\n", "\r\n").encode("utf-8-sig")
            z.writestr(NAME+"/"+name, data)
    with ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("Archive verification failed")
    print(archive, hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    package(p.parse_args().work.resolve())
