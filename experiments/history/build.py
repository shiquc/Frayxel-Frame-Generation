"""Build a D3D11 history probe from a private copy of the current SDK."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit


def specialize(shader, gpu):
    marker = "Texture2D<float4> vectors : register(t3);"
    shader = edit(shader, marker, marker + "\nTexture2D<float4> history : register(t6);")
    marker = "#ifdef FX_PROBE_REUSE\n    if (runnerCost == 1e6)"
    code = Path(__file__).with_name("candidate.hlsl").read_text(encoding="utf8")
    shader = edit(shader, marker, code + "\n" + marker)
    gpu = edit(gpu, "struct Frames {", """struct Frames {
    Texture spare;
    int savedLevel = -1;""")
    gpu = edit(gpu, "    Texture cut;", """    Texture cut;
    int historyLevel = -1;
    UINT historyMode = 0;""")
    gpu = edit(gpu, "flowOnly, training);", "flowOnly, training, advance);")
    gpu = edit(gpu, "bool training = false) {\n        ctx->CSSetConstantBuffers",
               "bool training = false, bool advance = false) {\n        ctx->CSSetConstantBuffers")
    marker = "            // Only the full-resolution pass uses the local 9-tap refinement."
    gpu = edit(gpu, marker, """            // Only a continuation has a shared endpoint. Swap two grids so the
            // previous field stays readable while estimating the current field.
            bool save = flowOnly && !training && historyMode && coarse &&
                        &*it - frames->levels.data() == historyLevel;
            if (save) {
                if (frames->savedLevel != historyLevel) {
                    frames->spare = Texture(device.Get(), (it->width+3)/4, (it->height+3)/4,
                                            DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite);
                } else if (advance) {
                    std::swap(it->flow, frames->spare);
                    ctx->CSSetShaderResources(6, 1, frames->spare.srv.GetAddressOf());
                    settings.passValue = historyMode;
                }
                frames->savedLevel = historyLevel;
            }
""" + marker)
    marker = "            coarse = it->flow.srv.Get();"
    gpu = edit(gpu, marker, """            if (settings.passValue) {
                ID3D11ShaderResourceView* emptyHistory = nullptr;
                ctx->CSSetShaderResources(6, 1, &emptyHistory);
            }
""" + marker)
    marker = "// Only in the offline probe DLL."
    gpu = edit(gpu, marker, """extern "C" FX_API int fxHistory(FxContext* s, UINT level, UINT mode) {
    if (!s || (level != 2 && level != 3) || mode > 3) return -1;
    s->historyLevel = int(level);
    s->historyMode = mode;
    if (s->frames) s->frames->savedLevel = -1;
    return 0;
}

""" + marker)
    return shader, gpu


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], src)
        files = (src / "frayxel/midpoint.hlsl", src / "native/gpu.cpp")
        for path, code in zip(files, specialize(*(p.read_text(encoding="utf8") for p in files))):
            path.write_bytes(code.encode())
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_flow_probe", "--parallel", "3"], check=True)
        shutil.copy2(files[0], folder / "history.hlsl")
        shutil.copy2(dest / "Release/frayxel_flow_probe.dll", folder / "history.dll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder.resolve())
