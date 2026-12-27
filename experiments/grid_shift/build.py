"""Build an external diagnostic harness. Re-evaluate only levels 0..k."""
import sys,subprocess
from pathlib import Path
from experiments.grid_shift.run import ROOT
from experiments.flow12.build import edit

HOOK=r"""
extern "C" FX_API int fxFreeze(FxContext* c, const wchar_t* file, int k, int x, int y) {
    try {
        if (!c || k < -1 || k>4 || c->bundle!=&fxshader::standard) return -1;
        if (file) {
            for(int j=0;j<3;++j) {
                auto pass=j==0?fxshader::Fine:j==1?fxshader::Sparse:fxshader::Estimate;
                auto code=fxshader::compile("#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n"+
                              fxshader::readSource(file),pass,true);
                check(c->device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),
                        nullptr,c->offsetShader[j].ReleaseAndGetAddressOf()),"grid probe");
            }
        }
        c->limitLevel=k;
        c->shiftX=x;
        c->shiftY=y;
        return 0;
    } catch(const std::exception& e){lastError=e.what();return -3;}
}
"""

def build(work,release):
    if ROOT in (work,*work.parents): raise ValueError(work)
    src=ROOT/'frayxel/midpoint.hlsl'
    assert src.read_bytes()==(release/'midpoint.hlsl').read_bytes()
    work.mkdir(parents=True)
    cpp=(ROOT/'native/gpu.cpp').read_text(encoding='utf8')
    cpp=edit(cpp,'struct FxContext {','''struct FxContext {
    int limitLevel=-1, shiftX=0, shiftY=0;
    ComPtr<ID3D11ComputeShader> offsetShader[3];''')
    mark='            const UINT tile = firstFlow && bundle ? 16 : 32;'
    cpp=edit(cpp,mark,'''            int level=int(&*it-frames->levels.data());
            if (limitLevel>=0 && level>limitLevel) {
                coarse=it->flow.srv.Get();
                continue;
            }
            if (level==limitLevel) {
                shader=offsetShader[fine?0:(large?1:2)].Get();
                settings.weights[0]=float(shiftX)/(1<<level);
                settings.weights[1]=float(shiftY)/(1<<level);
            }
'''+mark)
    (work/'gpu.cpp').write_text(cpp+HOOK,encoding='utf8')
    # Only parent lookups change coordinates. The luminance image is shifted.
    s=src.read_text(encoding='utf8')
    for old in ['float2 grid = (p + 0.5) / 8;', 'float2 cell = floor((p + 0.5) / 8 - 0.5);',
                'float2 center = (p + 0.5) * 0.5 - 0.5;', 'consistentPrior((p + 0.5) * 0.5 - 0.5)']:
        s=edit(s,old,old.replace('p + 0.5','p - weights[0].xy + 0.5'))
    (work/'offset.hlsl').write_text(s,encoding='utf8')
    (work/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(grid_shift LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN FX_EMBED_SHADERS FRAYXEL_BUILD FX_FLOW_READBACK)
include_directories("{ROOT.as_posix()}/native" "{release.as_posix()}")
add_library(probe SHARED gpu.cpp "{ROOT.as_posix()}/native/realtime_d3d11.cpp")
target_link_libraries(probe PRIVATE d3d11 dxgi d3dcompiler)
""",encoding='utf8')
    subprocess.run(['cmake','-S',work,'-B',work/'build','-A','x64'],check=True)
    subprocess.run(['cmake','--build',work/'build','--config','Release'],check=True)

if __name__=='__main__':
    build(*(Path(a).resolve() for a in sys.argv[1:]))
