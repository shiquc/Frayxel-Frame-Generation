"""Build a standalone Vulkan matching test using the existing device setup."""
from pathlib import Path
import csv
import subprocess
import sys

import cv2
import numpy as np

from experiments.precision.build import ROOT, edit
from experiments.motion_regions.check import hd

HERE = Path(__file__).resolve().parent


def configure(work, cache, compiler):
    work.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(("fp32", "fp16", "int32", "int8")):
        code = subprocess.check_output([compiler, "-V", "--target-env", "vulkan1.2",
                                       "-H", f"-DMODE={i}", HERE/"match.comp", "-o", name+".spv"], cwd=work)
        (work/(name+".txt")).write_bytes(code)
        if i in (1, 3) and (b"Capability Float16" if i == 1 else b"Capability Int8") not in code:
            raise ValueError(name)
    # Reuse the project's queue setup without linking or dispatching the SDK.
    src = (ROOT/"experiments/native_sdr/vk.cpp").read_text(encoding="utf8").split("    void run(")[0]
    src = src.replace("VK_API_VERSION_1_1", "VK_API_VERSION_1_2")
    src = edit(src, "        dev.pEnabledFeatures = &enabled;", """
        VkPhysicalDeviceShaderFloat16Int8Features types{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES};
        VkPhysicalDeviceFeatures2 supported{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
        supported.pNext = &types;
        vkGetPhysicalDeviceFeatures2(gpu, &supported);
        if (!types.shaderInt8 || !types.shaderFloat16 || !validBits)
            throw std::runtime_error("Missing precision or timestamp support");
        dev.pNext = &types;""")
    src = "\n".join(line for line in src.splitlines() if "fxDestroyVulkan" not in line and "fx.reset()" not in line)
    (work/"probe.h").write_text(src+"\n};\n", encoding="utf8")
    paths = dict(line.split("=", 1) for line in cache.read_text(encoding="utf8").splitlines()
                 if line.startswith(("Vulkan_INCLUDE_DIR:", "Vulkan_LIBRARY:")))
    (work/"CMakeLists.txt").write_text(f"""cmake_minimum_required(VERSION 3.20)
project(match LANGUAGES CXX)
add_executable(match "{HERE.as_posix()}/micro.cpp")
target_compile_features(match PRIVATE cxx_std_17)
target_include_directories(match PRIVATE "." "{ROOT.as_posix()}/native"
    "{ROOT.as_posix()}/experiments/native_sdr" "{paths['Vulkan_INCLUDE_DIR:PATH']}")
target_link_libraries(match PRIVATE "{paths['Vulkan_LIBRARY:FILEPATH']}")
""", encoding="utf8")
    subprocess.run(["cmake", "-S", work, "-B", work/"build", "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", work/"build", "--config", "Release"], check=True)


def run(root, work):
    with (work/"micro.csv").open("w", newline="") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow("clip adapter method round ms changed".split())
        for clip, _, seq, timed in hd(root):
            if not timed or len(seq) != 5:
                continue
            a, b = [cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.int32) for im in (seq[0], seq[-1])]
            (a + 256*b).tofile(work/"pair.bin")
            y, x = np.mgrid[2:1080:4, 2:1920:4]
            sample = lambda im, u, v: im[np.clip(v, 0, 1079), np.clip(u, 0, 1919)]
            expected = np.full(x.shape, 1 << 20, dtype=np.int32)
            for j in range(9):
                cost = 0
                for i in range(9):
                    u, v = x + 2*(i%3-1), y + 2*(i//3-1)
                    cost += abs(sample(a,u,v) - sample(b,u+j%3-1,v+j//3-1))
                expected = np.minimum(expected, cost*16+j)
            for adapter in (1, 0):
                rows = subprocess.check_output([work/"build/Release/match.exe", str(adapter)],
                                               cwd=work, text=True)
                for method, index, ms in csv.reader(rows.splitlines()):
                    result = np.fromfile(work/(method+".bin"), np.uint32).reshape(expected.shape)
                    diff = np.count_nonzero(result != expected)
                    if diff and method != "fp16":
                        raise ValueError((method, diff))
                    w.writerow([clip, adapter, method, index, ms, diff])


if __name__ == "__main__":
    root, work, cache, compiler = (Path(s).resolve() for s in sys.argv[1:])
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external directory")
    configure(work, cache, compiler)
    run(root, work)
