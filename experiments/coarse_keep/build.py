"""Compile just the external D3D11 test harness against the current SDK bundle."""
from pathlib import Path
import subprocess
import sys
from experiments.pan_luma.build import ROOT

HOOK = r"""
extern "C" FX_API int fxSwapSearch(FxContext* c, const wchar_t* file, bool sparse) {
    try {
        if (!c || c->color || c->bundle != &fxshader::standard) return -1;
        auto pass = sparse ? fxshader::Sparse : fxshader::Estimate;
        auto code = fxshader::compile("#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n" +
                                      fxshader::readSource(file), pass, true);
        auto& dst = sparse ? c->sparse : c->estimate;
        check(c->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
              nullptr, dst.ReleaseAndGetAddressOf()), "test pass");
        return 0;
    } catch(const std::exception& e) {
        lastError = e.what();
        return -3;
    }
}
"""

def build(work, release):
    if ROOT in (work,*work.parents):
        raise ValueError("Build outside git")
    assert (ROOT/'frayxel/midpoint.hlsl').read_bytes()==(release/'midpoint.hlsl').read_bytes()
    work.mkdir(parents=True)
    (work/'gpu.cpp').write_text((ROOT/'native/gpu.cpp').read_text(encoding='utf8')+HOOK,encoding='utf8')
    (work/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(coarse_keep LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN FX_EMBED_SHADERS FRAYXEL_BUILD FX_FLOW_READBACK)
include_directories("{ROOT.as_posix()}/native" "{release.as_posix()}")
add_library(probe SHARED gpu.cpp "{ROOT.as_posix()}/native/realtime_d3d11.cpp")
target_link_libraries(probe PRIVATE d3d11 dxgi d3dcompiler)
""",encoding='utf8')
    subprocess.run(['cmake','-S',work,'-B',work/'build','-A','x64'],check=True)
    subprocess.run(['cmake','--build',work/'build','--config','Release'],check=True)

if __name__=='__main__':
    build(*(Path(arg).resolve() for arg in sys.argv[1:]))
