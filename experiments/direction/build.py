"""Build an isolated grid correction pass with the unmodified SDK shader bundle."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.flow12.build import edit


def specialize(source, shader):
    source = edit(source, "struct Frames {", """struct Frames {
    Texture spare;
    int spareLevel = -1;""")
    source = edit(source, "    Texture cut;", """    Texture cut;
    ComPtr<ID3D11ComputeShader> correction;
    int correctionLevel = 0;
    UINT correctionMode = 0;""")
    marker = "            coarse = it->flow.srv.Get();"
    source = edit(source, marker, """            if (flowOnly && !training && correctionMode &&
                &*it - frames->levels.data() == correctionLevel) {
                if (frames->spareLevel != correctionLevel) {
                    frames->spare = Texture(device.Get(), (it->width+3)/4, (it->height+3)/4,
                                            DXGI_FORMAT_R16G16B16A16_FLOAT, readWrite);
                    frames->spareLevel = correctionLevel;
                }
                Settings params{it->width, it->height, UINT(correctionLevel), correctionMode, {}};
                run(correction.Get(), params, (it->width+31)/32, (it->height+31)/32,
                    it->luma.srv.Get(), it->flow.srv.Get(), 1, frames->spare.uav.Get());
                std::swap(it->flow, frames->spare);
            }
""" + marker)
    marker = "// Only in the offline probe DLL."
    return edit(source, marker, r'''extern "C" FX_API int fxDirection(FxContext* s, UINT level, UINT mode) {
    if (!s || level > 3 || mode > 3) return -1;
    if (!s->correction) {
        const char text[] = R"FX(''' + shader + r''')FX";
        ComPtr<ID3DBlob> bytes, errors;
        HRESULT hr = D3DCompile(text, sizeof(text)-1, nullptr, nullptr, nullptr, "correct", "cs_5_0",
                                D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &bytes, &errors);
        if (FAILED(hr)) {
            lastError = errors ? static_cast<const char*>(errors->GetBufferPointer()) : "Compile failed";
            return -1;
        }
        if (FAILED(s->device->CreateComputeShader(bytes->GetBufferPointer(), bytes->GetBufferSize(),
                                                  nullptr, &s->correction))) return -1;
    }
    s->correctionLevel = int(level);
    s->correctionMode = mode;
    return 0;
}
''' + marker)


def build(folder, release, shader=None, transform=specialize):
    folder.mkdir(exist_ok=True, parents=True)
    root = Path(__file__).resolve().parents[2]
    shutil.copy2(release / "frayxel_flow_probe.dll", folder / "base.dll")
    for name in ("base", "direction"):
        shutil.copy2(release / "midpoint.hlsl", folder / (name + ".hlsl"))
    with TemporaryDirectory(dir=folder) as temp:
        src = Path(temp)
        text = (root / "native/gpu.cpp").read_text(encoding="utf8")
        if shader is None:
            shader = Path(__file__).with_name("direction.hlsl").read_text(encoding="utf8")
        (src / "gpu.cpp").write_bytes(transform(text, shader).encode())
        (src / "CMakeLists.txt").write_text("""cmake_minimum_required(VERSION 3.20)
project(Direction LANGUAGES CXX)
add_library(direction SHARED gpu.cpp)
target_compile_features(direction PRIVATE cxx_std_17)
target_compile_definitions(direction PRIVATE FRAYXEL_BUILD NOMINMAX WIN32_LEAN_AND_MEAN
    FX_EMBED_SHADERS FX_FLOW_READBACK FX_AUTO_PAN)
target_include_directories(direction PRIVATE "${NATIVE}" "${BUNDLE}")
target_link_libraries(direction PRIVATE d3d11 dxgi d3dcompiler)
""", encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        f"-DNATIVE={root / 'native'}", f"-DBUNDLE={release}"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release"], check=True)
        shutil.copy2(dest / "Release/direction.dll", folder / "direction.dll")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("release", type=Path)
    args = p.parse_args()
    build(args.folder.resolve(), args.release.resolve())
