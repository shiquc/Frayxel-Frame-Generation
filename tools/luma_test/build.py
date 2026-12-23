"""Build x64 /MT probes and the two isolated sets of v0.7.5 DLLs."""
from pathlib import Path
import subprocess
import sys

from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def paired():
    source = (ROOT/"experiments/native_sdr/d3d11.cpp").read_text(encoding="utf8")
    source = edit(source, '#include "../../tests/texture_host.h"',
                  '#include "texture_host.h"\n#include <filesystem>\n#include <type_traits>')
    source = edit(source, 'Plan p(argc, argv);\n    Host host(FX_SHADER_STANDARD, p.adapter);', r'''
    const bool compare = argc == 10 && std::string(argv[8]) == "--bench";
    const bool fast = argc == 9 && std::string(argv[8]) == "--fast";
    const bool two = argc == 9 && std::string(argv[8]) == "--two";
    Plan p(argc - int(compare || fast || two), argv);
    Host host(fast ? FX_SHADER_PERFORMANCE : FX_SHADER_STANDARD, p.adapter);
    if ((compare || two) && fxSetLumaMode(host.direct.get(), FX_LUMA_MIXED))
        throw std::runtime_error(fxLastError());
    std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> module(nullptr, FreeLibrary);
    Context baseline(nullptr, fxDestroy);
    decltype(&fxInterpolateD3D11) baseSubmit = nullptr;
    if (compare) {
        auto path = std::filesystem::absolute(argv[9]);
        module.reset(LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                  LOAD_LIBRARY_SEARCH_SYSTEM32));
        if (!module || module.get() == GetModuleHandleW(L"frayxel_gpu.dll"))
            throw std::runtime_error("Missing separate D3D11 baseline");
        auto create = reinterpret_cast<decltype(&fxCreateD3D11)>(GetProcAddress(module.get(), "fxCreateD3D11"));
        auto destroy = reinterpret_cast<decltype(&fxDestroy)>(GetProcAddress(module.get(), "fxDestroy"));
        baseSubmit = reinterpret_cast<decltype(baseSubmit)>(GetProcAddress(module.get(), "fxInterpolateD3D11"));
        if (!create || !destroy || !baseSubmit) throw std::runtime_error("Missing D3D11 entry");
        baseline = Context(create(FX_SHADER_STANDARD, host.device.Get()), destroy);
        if (!baseline) throw std::runtime_error("Cannot create baseline");
    }''')
    return edit(source, '            submit();\n            host.ctx->End(stamps[i + 1].Get());', '''
            if (compare && (i%4 == 1 || i%4 == 2)) {
                if (baseSubmit(baseline.get(), in[0].Get(), in[1].Get(), p.n, slots, p.n - 1))
                    throw std::runtime_error("D3D11 baseline failed");
            } else submit();
            host.ctx->End(stamps[i + 1].Get());''')


def build(work, release, layers, variant):
    if ROOT in (work, *work.parents):
        raise ValueError("Build outside the repository")
    work.mkdir(parents=True, exist_ok=True)
    if (release/"midpoint.hlsl").read_bytes() != (ROOT/"frayxel/midpoint.hlsl").read_bytes():
        raise ValueError("Check release")
    cache = (release.parent/"CMakeCache.txt").read_text(encoding="utf8")
    cfg = dict(line.split("=", 1) for line in cache.splitlines()
               if line.startswith(("Vulkan_INCLUDE_DIR:", "Vulkan_LIBRARY:")))
    (work/"paired.cpp").write_text(paired(), encoding="utf8")
    subprocess.run(["cmake", "-S", HERE, "-B", work, "-A", "x64", f"-Drelease={release.as_posix()}",
                    f"-Dlayers={layers.as_posix()}", f"-Dvariant={variant.as_posix()}",
                    "-Dvk_include="+cfg["Vulkan_INCLUDE_DIR:PATH"], "-Dvk_lib="+cfg["Vulkan_LIBRARY:FILEPATH"]], check=True)
    subprocess.run(["cmake", "--build", work, "--config", "Release", "--parallel", "4"], check=True)


if __name__ == "__main__":
    build(*(Path(s).resolve() for s in sys.argv[1:]))
