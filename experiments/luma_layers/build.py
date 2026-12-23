"""Change only the number of compact luminance levels in external D3D11 builds."""
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.flow12.build import edit

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
METHODS = ("base", "one", "two", "three", "four", "all8")


def build(work, release):
    if ROOT in (work, *work.parents) or work == release:
        raise ValueError("Use a new external directory")
    work.mkdir(parents=True)
    if (ROOT/"frayxel/midpoint.hlsl").read_bytes() != (release/"midpoint.hlsl").read_bytes():
        raise ValueError("Check v0.7.5 shaders")
    src = (ROOT/"native/gpu.cpp").read_text(encoding="utf8")
    src = edit(src, "mode == FX_LUMA_MIXED && index < 4", "mode == FX_LUMA_MIXED && index < COMPACT_LEVELS")
    (work/"gpu.cpp").write_text(src, encoding="utf8")
    project = f"""cmake_minimum_required(VERSION 3.20)
project(luma_layers LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN FX_EMBED_SHADERS FRAYXEL_BUILD)
include_directories("{ROOT.as_posix()}/native" "{release.as_posix()}")
"""
    for count, method in enumerate(METHODS[1:4], 1):
        project += f"""add_library({method} SHARED gpu.cpp "{ROOT.as_posix()}/native/realtime_d3d11.cpp")
target_compile_definitions({method} PRIVATE COMPACT_LEVELS={count})
target_link_libraries({method} PRIVATE d3d11 dxgi d3dcompiler)
"""
    (work/"CMakeLists.txt").write_text(project, encoding="utf8")
    dest = work/"build"
    subprocess.run(["cmake", "-S", work, "-B", dest, "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", dest, "--config", "Release", "--parallel", "3"], check=True)
    for m in METHODS:
        dll = dest/"Release"/(m+".dll") if m in METHODS[1:4] else release/"frayxel_gpu.dll"
        shutil.copy2(dll, work/(m+".dll"))
        shutil.copy2(release/"midpoint.hlsl", work/(m+".hlsl"))
    shutil.copy2(release/"midpoint-performance.hlsl", work/"midpoint-performance.hlsl")


if __name__ == "__main__":
    build(*(Path(s).resolve() for s in sys.argv[1:]))
