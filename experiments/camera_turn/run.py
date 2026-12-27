"""Substitute only Estimate on the standard SDR D3D11 probe."""
from contextlib import ExitStack,contextmanager
import ctypes as ct
import os,sys
from pathlib import Path
from unittest.mock import patch
from experiments.coarse_keep import run as old, review
from experiments.flow12.build import edit

HERE=Path(__file__).resolve().parent
MODES={'guard':'', 'loose':'LOOSE', 'both':'BOTH', 'off':'OFF'}
MODES.update(verify='VERIFY',strong='VERIFY STRONG',band='VERIFY BAND')

def shader(mode):
    s=(old.ROOT/'frayxel/midpoint.hlsl').read_text(encoding='utf8')
    code=(HERE/'yaw.hlsl').read_text(encoding='utf8')
    s=edit(s,'#ifdef FX_PROBE_REUSE\n// Keep',code+'\n#ifdef FX_PROBE_REUSE\n// Keep')
    s=edit(s,'float2 search(float2 p, float2 prior, bool reverse) {',
           'float2 search(float2 p, float2 prior, bool reverse, float yaw) {')
    s=edit(s,'    return best;\n}\n#undef TRACK_RUNNER',
           '    return checkYaw(p,reverse,best,cost,spacing,yaw);\n}\n#undef TRACK_RUNNER')
    s=edit(s,'void estimate(uint2 id : SV_DispatchThreadID) {','''void estimate(uint2 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    float yaw=0;
    uint extent=max(size.x,size.y);
#ifndef OFF
#ifdef BOTH
    if (!coarsest && extent>100 && extent<=400) yaw=fitYaw(lane);
#else
    if (!coarsest && extent>100 && extent<=200) yaw=fitYaw(lane);
#endif
#endif''')
    s=edit(s,'float4(search(p, prior.xy, false), search(p, prior.zw, true))',
             'float4(search(p, prior.xy, false, yaw), search(p, prior.zw, true, yaw))')
    return ''.join('#define '+m+' 1\n' for m in MODES[mode].split())+s

@contextmanager
def devices(work,card,names):
    if len(names)!=len(set(names)):raise ValueError(names)
    with ExitStack() as stack:
        dev={}
        for m in names:
            with patch.dict(os.environ,FRAYXEL_DLL=str(work/'build/Release/probe.dll')):
                g=stack.enter_context(old.D3D11(card,shader=old.ROOT/'frayxel/midpoint.hlsl'))
            assert g.embedded_shaders
            if m!='base':
                f=work/(m+'.hlsl')
                f.write_text(shader(m),encoding='utf8')
                swap=g.lib.fxSwapSearch
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_bool]
                if swap(g.handle,str(f),False):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
        yield dev

if __name__=='__main__':
    if sys.argv[2]=='review':
        with patch.object(review,'devices',devices):
            review.review(Path(sys.argv[1]),Path(sys.argv[3]),sys.argv[4])
    else:
        with patch.object(old,'devices',devices):
            old.main()
