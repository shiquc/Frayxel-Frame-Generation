"""Build isolated native variants with the v0.7.5 shader bundles."""
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APIS = ("d3d12", "vk")


def build(work, release):
    if ROOT in (work, *work.parents) or work == release:
        raise ValueError("Use a new external directory")
    if (release/"midpoint.hlsl").read_bytes() != (ROOT/"frayxel/midpoint.hlsl").read_bytes():
        raise ValueError("Check reference shader")
    work.mkdir(parents=True)
    src = work/"src"
    shutil.copytree(ROOT/"native", src, ignore=shutil.ignore_patterns("*.obj", "*.dll"))

    def change(file, *pairs):
        path = src/file
        s = path.read_text(encoding="utf8")
        for before, after in pairs:
            s = edit(s, before, after)
        path.write_text(s, encoding="utf8")

    # Reproduce the original two-level experiment with the release kernels.
    # Its coarser levels deliberately read back the compact search images.
    change("dispatch_graph.h", ("U id = addLevel(Luma);", """const bool compact =
                !model && v.color == FX_COLOR_SDR && !v.performance && !v.half && levels.size() < 2;
            U id = addLevel(compact ? ByteLuma : Luma);"""))

    cache = (release.parent/"CMakeCache.txt").read_text(encoding="utf8")
    paths = dict(line.split("=", 1) for line in cache.splitlines()
                 if line.startswith(("Vulkan_INCLUDE_DIR:", "Vulkan_LIBRARY:")))
    bundles = release.parent/"experiments/native_sdr"
    cmake = f"""cmake_minimum_required(VERSION 3.20)
project(native_luma LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN)
include_directories("{src.as_posix()}" "{bundles.as_posix()}" "{paths['Vulkan_INCLUDE_DIR:PATH']}")
add_library(frayxel_d3d12 SHARED src/d3d12.cpp)
target_compile_definitions(frayxel_d3d12 PRIVATE FX12_BUILD)
target_link_libraries(frayxel_d3d12 PRIVATE d3d12)
add_library(frayxel_vk SHARED src/vk.cpp)
target_compile_definitions(frayxel_vk PRIVATE FXVK_BUILD)
target_link_libraries(frayxel_vk PRIVATE "{paths['Vulkan_LIBRARY:FILEPATH']}")
foreach(api d3d12 vk)
  add_executable(reader_${{api}} "{HERE.as_posix()}/reader.cpp")
  target_link_libraries(reader_${{api}} PRIVATE frayxel_${{api}} dxgi)
endforeach()
target_compile_definitions(reader_vk PRIVATE SAMPLE_VULKAN)
target_link_libraries(reader_vk PRIVATE "{paths['Vulkan_LIBRARY:FILEPATH']}")
target_link_libraries(reader_d3d12 PRIVATE d3d12)
"""
    (work/"CMakeLists.txt").write_text(cmake, encoding="utf8")
    dest = work/"build"
    subprocess.run(["cmake", "-S", work, "-B", dest, "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", dest, "--config", "Release", "--parallel", "3"], check=True)
    for m in ("base", "two"):
        folder = work/m/"Release"
        folder.mkdir(parents=True, exist_ok=True)
        for api in APIS:
            lib = f"frayxel_{api}.dll"
            shutil.copy2((release if m == "base" else dest/"Release")/lib, folder/lib)
            shutil.copy2(dest/"Release"/f"reader_{api}.exe", folder)
            for app in (f"sdr_{api}.exe", f"rt_{api}_test.exe"):
                shutil.copy2(release/app, folder)


if __name__ == "__main__":
    build(*(Path(s).resolve() for s in sys.argv[1:]))
