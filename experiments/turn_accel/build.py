"""Private D3D11 probe for fixed-gap 2x/4x sequences, standard SDR only."""
from pathlib import Path
import sys,subprocess
from experiments.flow12.build import edit
from experiments.pan_luma.build import ROOT
from experiments.camera_turn.run import shader

HERE=Path(__file__).resolve().parent

def native():
    s=(ROOT/'native/gpu.cpp').read_text(encoding='utf8')
    s=edit(s,'    Texture cut;', '''    Texture cut, stateNow, stateOld, stateRead;
    ComPtr<ID3D11ComputeShader> curveSingle,curvePair;
    float curveGain=0;
    UINT curveMode=0;
    bool hasSeed=false;''')
    s=edit(s,'        estimateFlow(io.a.srv.Get()', '''        if (curveSingle) {
            std::swap(stateNow,stateOld);
            hasSeed=advance;
        }
        estimateFlow(io.a.srv.Get()''')
    start='            run(shader, settings, (it->width+tile-1)/tile'
    s=edit(s,start,'''            UINT edge=std::max(it->width,it->height);
            bool update=curveSingle && coarse && edge>100 && edge<=200;
            if (update) {
                settings.passValue=hasSeed ? curveMode : 0u;
                if (hasSeed) ctx->CSSetShaderResources(6,1,stateOld.srv.GetAddressOf());
                ctx->CSSetUnorderedAccessViews(0,1,stateNow.uav.GetAddressOf(),nullptr);
            }
'''+start)
    end='                it->luma.srv.Get(), coarse, 1, it->flow.uav.Get());'
    s=edit(s,end,end+'''
            if (update) {
                ID3D11ShaderResourceView* clearIn=nullptr;
                ID3D11UnorderedAccessView* clearOut=nullptr;
                ctx->CSSetShaderResources(6,1,&clearIn);
                ctx->CSSetUnorderedAccessViews(0,1,&clearOut,nullptr);
            }''')
    mark='            run(shader, settings, (settings.width+gx-1)/gx, (settings.height+gy-1)/gy,\n                nullptr, frames->levels[first].flow.srv.Get(), 2, outputs[i-1]);'
    s=edit(s,mark,'''            bool curved=curveSingle && curveGain>0 && hasSeed;
            if(curved) {
                settings.weights[4]=curveGain;
                if(2*i==multiplier) settings.weights[121]=settings.weights[122]=0.5f;
                shader=mirror ? curvePair.Get() : curveSingle.Get();
            }
            run(shader, settings, (settings.width+gx-1)/gx, (settings.height+gy-1)/gy,
                curved ? stateNow.srv.Get() : nullptr, frames->levels[first].flow.srv.Get(), 2, outputs[i-1]);''')
    return s+'\n'+(HERE/'hook.cpp').read_text(encoding='utf-8-sig')

def source():
    s=shader('verify')
    s=edit(s,'float fitYaw(uint lane) {','float fitYaw(uint lane, out float measured) {')
    mark='    if (abs(winner)<5 || best+0.08>yawZero*0.80) return 0;'
    s=edit(s,mark,'''    measured=best+0.08<=yawZero*0.80 ? winner : (winner==0 && yawZero<0.45 ? 0 : 1000);
'''+mark)
    mark='    if (!coarsest && extent>100 && extent<=200) yaw=fitYaw(lane);'
    s=edit(s,mark,'''    if (!coarsest && extent>100 && extent<=200) {
        float measured;
        yaw=fitYaw(lane,measured);
        if (all(id==0)) saveCurve(measured,yaw);
    }''')
    code=(HERE/'curve.hlsl').read_text(encoding='utf-8-sig')
    s=edit(s,'groupshared uint yawBest;',code+'\ngroupshared uint yawBest;')
    s=edit(s,'#define PHASE weights[30].yz','static float2 PHASE;')
    s=edit(s,'    float2 residual = candidates(id, a, b, raw);','''#if defined(FX_TIMED) && !defined(FX_TIMED_PAIR)
    PHASE=adjustTime(weights[30].yz);
#endif
    float2 residual = candidates(id, a, b, raw);''')
    for slot in ('[30].yz','[0].xy'):
        s=s.replace('    PHASE = weights'+slot+';', '    PHASE = adjustTime(weights'+slot+');',1)
    return s

def build(work,release):
    if ROOT in (work,*work.parents):raise ValueError(work)
    assert (ROOT/'frayxel/midpoint.hlsl').read_bytes()==(release/'midpoint.hlsl').read_bytes()
    work.mkdir(parents=True,exist_ok=True)
    if (work/'CMakeLists.txt').exists():raise FileExistsError(work)
    (work/'gpu.cpp').write_text(native(),encoding='utf8')
    (work/'curve.hlsl').write_text(source(),encoding='utf8')
    (work/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(turn_accel LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN FX_EMBED_SHADERS FRAYXEL_BUILD)
include_directories("{ROOT.as_posix()}/native" "{release.as_posix()}")
add_library(probe SHARED gpu.cpp "{ROOT.as_posix()}/native/realtime_d3d11.cpp")
target_link_libraries(probe PRIVATE d3d11 dxgi d3dcompiler)
""",encoding='utf8')
    subprocess.run(['cmake','-S',work,'-B',work/'build','-A','x64'],check=True)
    subprocess.run(['cmake','--build',work/'build','--config','Release'],check=True)

if __name__=='__main__':build(*(Path(p).resolve() for p in sys.argv[1:]))
