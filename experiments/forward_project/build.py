"""Build outside the source tree. Use the independent level probe for known-motion controls."""
import subprocess,sys
from pathlib import Path
from experiments.level_trace.build import ROOT, HOOK as TRACE, shader as trace_shader, edit

HOOK=r"""
extern "C" FX_API int fxSwapCompose(FxContext* c,const wchar_t* file) {
    try {
        if (!c || c->color || c->bundle!=&fxshader::standard) return -1;
        auto src="#define FX_AUTO_CUT 1\n"+fxshader::readSource(file);
        for (auto pass : {fxshader::Flow,fxshader::Timed,fxshader::Luma}) {
            auto blob=fxshader::compile(pass==fxshader::Luma ? "#define BUILD_PROJECT 1\n"+src : src,pass,true);
            auto& dst=pass==fxshader::Flow ? c->composeFlow : pass==fxshader::Timed ? c->composeAt : c->project;
            check(c->device->CreateComputeShader(blob->GetBufferPointer(),blob->GetBufferSize(),
                     nullptr,dst.ReleaseAndGetAddressOf()),"swap composition");
        }
        return 0;
    } catch(const std::exception& e) {
        lastError=e.what();
        return -3;
    }
}
"""
PASS=r"""
        if (project) {
            if (first || packed || times || !settings.passValue || (multiplier!=2 && multiplier!=4))
                throw std::invalid_argument("Expected standard 2x/4x RGBA");
            UINT w=(settings.width+3)/4, h=(settings.height+3)/4;
            if (!landing.resource || mapWidth!=w || mapHeight!=h) {
                landing=Texture(device.Get(),w,h*3,DXGI_FORMAT_R32_UINT,readWrite);
                mapWidth=w; mapHeight=h;
            }
            UINT zero[4]{};
            ctx->ClearUnorderedAccessViewUint(landing.uav.Get(),zero);
            settings.passValue=multiplier;
            run(project.Get(),settings,(w+7)/8,(h+7)/8,nullptr,frames->levels[0].flow.srv.Get(),
                3,landing.uav.Get());
            ctx->CSSetShaderResources(6,1,landing.srv.GetAddressOf());
        }
"""

def build(work,release):
    if ROOT in (work,*work.parents): raise ValueError(work)
    src=ROOT/'frayxel/midpoint.hlsl'
    assert src.read_bytes()==(release/'midpoint.hlsl').read_bytes()
    work.mkdir(parents=True,exist_ok=True)
    cpp=(ROOT/'native/gpu.cpp').read_text(encoding='utf8')
    cpp=edit(cpp,'struct FxContext {','''struct FxContext {
    Texture landing;
    UINT mapWidth=0,mapHeight=0;
    ComPtr<ID3D11ComputeShader> project;
    int probeLevel=-1, probeMode=0;
    float tol2=0;
    ComPtr<ID3D11ShaderResourceView> label;
    ComPtr<ID3D11ComputeShader> probe[4];''')
    mark='            const UINT tile = firstFlow && bundle ? 16 : 32;'
    cpp=edit(cpp,mark,'''            if (&*it-frames->levels.data()==probeLevel) {
                shader=probe[firstFlow?3:fine?0:large?1:2].Get();
                ctx->CSSetShaderResources(6,1,label.GetAddressOf());
                settings.passValue=probeMode;
                settings.weights[0]=tol2;
            }
'''+mark)
    mark='        const size_t first = firstLevel(settings.passValue != 0);'
    cpp=edit(cpp,mark,mark+PASS)
    mark='        if (pixelArt && settings.passValue) {'
    cpp=edit(cpp,mark,'''        if (project) {
            ID3D11ShaderResourceView* none=nullptr;
            ctx->CSSetShaderResources(6,1,&none);
        }
'''+mark)
    (work/'gpu.cpp').write_text(cpp+TRACE+HOOK,encoding='utf8')
    (work/'probe.hlsl').write_text(trace_shader(src.read_text(encoding='utf8')),encoding='utf8')
    (work/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(forward_project LANGUAGES CXX)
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
