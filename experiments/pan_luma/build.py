"""External D3D11 test engine, with selectable passes and offline flow readback."""
from pathlib import Path
import shutil
import subprocess
import sys
from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

HOOK = r"""
extern "C" FX_API int fxTestPass(FxContext* c, const wchar_t* file, int index) {
    try {
        if (!c || c->color || c->bundle != &fxshader::standard) return -1;
        if (index == 113) {
            c->testVerify = true;
            index = 13;
        }
        auto pass = static_cast<fxshader::Pass>(index);
        auto dst = pass == fxshader::Luma ? std::addressof(c->splitLuma) :
                   pass == fxshader::Shrink ? std::addressof(c->splitShrink) :
                   pass == fxshader::WideMotion ? std::addressof(c->wideCoarse) :
                   pass == fxshader::Estimate ? std::addressof(c->estimate) :
                   pass == fxshader::Fine ? std::addressof(c->refine) :
                   pass == fxshader::Sparse ? std::addressof(c->sparse) : nullptr;
        if (!dst) return -2;
        auto code = fxshader::compile("#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n" +
                                      fxshader::readSource(file), pass, true);
        check(c->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
              nullptr, dst->ReleaseAndGetAddressOf()), "test pass");
        return 0;
    } catch(const std::exception& e) {
        lastError = e.what();
        return -3;
    }
}
"""


def build(work, release):
    if ROOT in (work, *work.parents):
        raise ValueError("Build outside git")
    work.mkdir(parents=True)
    assert (ROOT/"frayxel/midpoint.hlsl").read_bytes() == (release/"midpoint.hlsl").read_bytes()
    src = (ROOT/"native/gpu.cpp").read_text(encoding="utf8")
    src = edit(src, "mode == FX_LUMA_MIXED && index < 4", "mode == FX_LUMA_MIXED && index < 2")
    src = edit(src, "bool pixelArt = false;", "bool testVerify = false;\n    bool pixelArt = false;")
    src = edit(src, "Texture luma, flow;", "Texture luma, flow, precise;")
    src = edit(src, "bool testVerify = false;", """ComPtr<ID3D11ComputeShader> splitLuma, splitShrink;
    bool testVerify = false;""")
    src = edit(src,"            settings.weights[123] = float(color);\n            run(shader, settings, (level.width+7)/8,",
               """            settings.weights[123] = float(color);
            if (splitLuma && !splitShrink && !color && !first && flowOnly && i==0 &&
                lumaMode == FX_LUMA_MIXED && frames->levels.size()>=2) {
                auto& mid = frames->levels[1];
                if (!mid.precise.resource)
                    mid.precise = Texture(device.Get(),mid.width,mid.height,DXGI_FORMAT_R16G16_FLOAT,readWrite);
                ID3D11UnorderedAccessView* dst[] = {mid.luma.uav.Get(),mid.precise.uav.Get()};
                ctx->CSSetUnorderedAccessViews(4,2,dst,nullptr);
                run(splitLuma.Get(),settings,(mid.width+7)/8,(mid.height+7)/8,
                    nullptr,nullptr,0,level.luma.uav.Get());
                ID3D11UnorderedAccessView* clear[2]{};
                ctx->CSSetUnorderedAccessViews(4,2,clear,nullptr);
                previous = mid.precise.srv.Get();
                ++i;
                continue;
            }
            const bool split = splitLuma && splitShrink && !color && !first && flowOnly &&
                lumaMode == FX_LUMA_MIXED && i < 2;
            if (split) {
                if (!level.precise.resource)
                    level.precise = Texture(device.Get(), level.width, level.height, DXGI_FORMAT_R16G16_FLOAT, readWrite);
                ctx->CSSetUnorderedAccessViews(4, 1, level.precise.uav.GetAddressOf(), nullptr);
                shader = i ? splitShrink.Get() : splitLuma.Get();
            }
            run(shader, settings, (level.width+7)/8,""")
    src = edit(src,"            previous = level.luma.srv.Get();","""            if (split) {
                ID3D11UnorderedAccessView* empty = nullptr;
                ctx->CSSetUnorderedAccessViews(4, 1, &empty, nullptr);
            }
            previous = split ? level.precise.srv.Get() : level.luma.srv.Get();""")
    src = edit(src,"it->luma.srv.Get(), coarse, 1, it->flow.uav.Get());",
               """it->luma.srv.Get(), (testVerify && firstFlow && shader == wideCoarse.Get()
                    && frames->levels.size() == 6) ? frames->levels[3].luma.srv.Get() : coarse,
                1, it->flow.uav.Get());""")
    (work/"gpu.cpp").write_text(src+HOOK, encoding="utf8")
    (work/"CMakeLists.txt").write_text(f"""cmake_minimum_required(VERSION 3.20)
project(pan_luma LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN FX_EMBED_SHADERS FRAYXEL_BUILD FX_FLOW_READBACK)
include_directories("{ROOT.as_posix()}/native" "{release.as_posix()}")
add_library(probe SHARED gpu.cpp "{ROOT.as_posix()}/native/realtime_d3d11.cpp")
target_link_libraries(probe PRIVATE d3d11 dxgi d3dcompiler)
""", encoding="utf8")
    subprocess.run(["cmake", "-S", work, "-B", work/"build", "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", work/"build", "--config", "Release"], check=True)
    shutil.copyfile(work/"build/Release/probe.dll", work/"probe.dll")
    shutil.copyfile(release/"frayxel_gpu.dll", work/"base.dll")
    for name in ("probe", "base"):
        shutil.copyfile(release/"midpoint.hlsl", work/(name+".hlsl"))


if __name__ == "__main__":
    build(*(Path(s).resolve() for s in sys.argv[1:]))
