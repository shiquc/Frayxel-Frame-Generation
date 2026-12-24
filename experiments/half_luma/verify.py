"""Run the SDK parity test and repeat its performance sequence for each trial."""
from pathlib import Path
import subprocess
import sys

from experiments.half_luma.build import edit, ROOT


def verify(work):
    source = (ROOT/"tests/realtime.cpp").read_text(encoding="utf8")
    source = edit(source, "void sequence(Host& host, bool performance)",
                  "void sequence(Host& host, bool performance, int mode)")
    source = edit(source, "config.lumaMode = FX_LUMA_MIXED;", "config.lumaMode = mode;")
    source = edit(source, "fxSetLumaMode(host.memory.get(), FX_LUMA_MIXED)",
                  "fxSetLumaMode(host.memory.get(), mode)")
    source = edit(source, "sequence(host, performance);", """sequence(host, performance, FX_LUMA_MIXED);
        if (performance) for (int mode : {0, 1, 3}) {
            Host trial(FX_SHADER_PERFORMANCE, argc > 1 ? std::stoul(argv[1]) : 0);
            sequence(trial, true, mode);
            std::cout << "Performance parity: " << mode << "\\n";
        }""")
    (work/"verify.cpp").write_text(source, encoding="utf8")
    cmake = work/"CMakeLists.txt"
    if "add_executable(verify " not in cmake.read_text(encoding="utf8"):
        with cmake.open("a",encoding="utf8") as f:
            f.write("add_executable(verify verify.cpp)\ntarget_link_libraries(verify PRIVATE probe d3d11 dxgi)\n")
    subprocess.run(["cmake","--build",work/"build","--config","Release"],check=True)
    for card in (1,0):
        subprocess.run([work/"build/Release/verify.exe",str(card)],check=True)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
