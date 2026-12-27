"""External D3D11 instrumented search, with normal parents and refinement."""
from pathlib import Path
import subprocess, sys
from experiments.flow12.build import edit
from experiments.pan_luma.build import ROOT

HOOK=r"""
extern "C" FX_API int fxTrace(FxContext* c, const wchar_t* file, int level, int mode,
                             float tol2, UINT w, UINT h, const float* data) {
    try {
        if (!c || c->bundle!=&fxshader::standard || level>5) return -1;
        if (file) {
            fxshader::Pass passes[]={fxshader::Fine,fxshader::Sparse,fxshader::Estimate,fxshader::WideMotion};
            for (int j=0;j<4;j++) {
                auto code=fxshader::compile("#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n"+
                              fxshader::readSource(file),passes[j],true);
                check(c->device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),
                        nullptr,c->probe[j].ReleaseAndGetAddressOf()),"trace");
            }
        }
        if (data) {
            D3D11_TEXTURE2D_DESC d{};
            d.Width=w; d.Height=h; d.MipLevels=d.ArraySize=d.SampleDesc.Count=1;
            d.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;
            d.Usage=D3D11_USAGE_IMMUTABLE; d.BindFlags=D3D11_BIND_SHADER_RESOURCE;
            D3D11_SUBRESOURCE_DATA upload{data,w*16,0};
            ComPtr<ID3D11Texture2D> tex;
            check(c->device->CreateTexture2D(&d,&upload,&tex),"reference");
            check(c->device->CreateShaderResourceView(tex.Get(),nullptr,c->label.ReleaseAndGetAddressOf()),"reference");
        }
        c->probeLevel=level; c->probeMode=mode; c->tol2=tol2;
        return 0;
    } catch(const std::exception& e){lastError=e.what();return -3;}
}
"""

def shader(s):
    mark='float2 patchCosts(float2 center'
    extra=Path(__file__).with_name('trace.hlsl').read_text(encoding='utf-8-sig')
    s=edit(s,mark,extra+'\n'+mark)
    mark='float2 cost = patchCosts(center, delta, spacing);'
    s=edit(s,mark,'observe(delta, reverse);\n    '+mark)
    for end,observe in [(';','observe(d,false); observe(d,true);'),
                        (' + penalty;','if (cost.x > trigger) observe(d,false); if (cost.y > trigger) observe(d,true);')]:
        mark='float2 trial = patchCosts(p, d, spacing) + strength * length(d)'+end
        s=edit(s,mark,mark+'\n            '+observe)
    s=edit(s,'trial = pairedCoarse(p, local);','startTrace(id);\n        trial = pairedCoarse(p, local);')
    s=edit(s,'cut ? CUT_MOTION.xxxx : trial;', 'cut ? CUT_MOTION.xxxx : finishTrace(trial);')
    return edit(s,'nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));',
                '''startTrace(id);
    float2 fwd = search(p, prior.xy, false);
    float2 rev = search(p, prior.zw, true);
    nextVectors[id] = finishTrace(float4(fwd,rev));''')

def build(work,release):
    if ROOT in (work,*work.parents): raise ValueError(work)
    src=ROOT/'frayxel/midpoint.hlsl'
    assert src.read_bytes()==(release/'midpoint.hlsl').read_bytes()
    work.mkdir(parents=True,exist_ok=True)
    cpp=(ROOT/'native/gpu.cpp').read_text(encoding='utf8')
    cpp=edit(cpp,'struct FxContext {','''struct FxContext {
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
    (work/'gpu.cpp').write_text(cpp+HOOK,encoding='utf8')
    (work/'probe.hlsl').write_text(shader(src.read_text(encoding='utf8')),encoding='utf8')
    (work/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(level_trace LANGUAGES CXX)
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
