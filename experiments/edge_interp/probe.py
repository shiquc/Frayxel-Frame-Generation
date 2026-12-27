from experiments.grid_shift.run import *
from experiments.flow12.build import edit
from experiments.side11.bench import rgba
from contextlib import contextmanager
import ctypes as ct
from experiments.coarse_keep.run import D3D11
import os
from unittest.mock import patch

HERE=Path(__file__).parent
SOURCE_FILE=ROOT/'frayxel/midpoint.hlsl'

def shader(name):
    s=SOURCE_FILE.read_text(encoding='utf8')
    if name=='same':return s
    if name in ('wide_both','reuse_next'):
        if name=='wide_both':
            return shader('agree_both').replace('1.5-0.5*nearError','1.5-0.2*nearError')
        s=edit(s,'float2 q = p - distanceToSource * motion(next, reverse);','''float2 later = motion(next,reverse);
    float2 inverse = -motion(p,!reverse);
    float error1 = length(initial-inverse);
    float error2 = length(later-inverse);
    float support = saturate((error2-error1-0.75)*0.5)*saturate(1.5-0.5*error1);
    float2 q = p - distanceToSource * lerp(later,initial,support);''')
        return s
    mode,where=name.split('_')
    assert mode in ('joint','verify','agree') and where in ('start','next','both')
    code=(HERE/'edge.hlsl').read_text(encoding='utf-8-sig')
    s=edit(s,'struct Candidate {',code+'\nstruct Candidate {')
    if where in ('start','both'):
        s=edit(s,'    float2 start = p + distanceToSource * motion(p, !reverse);\n    float2 initial = motion(start, reverse);',
               '    float2 start = p + distanceToSource * motion(p, !reverse);\n    float2 initial = edgeMotion(start,reverse,-motion(p,!reverse));')
    if where in ('next','both'):
        s=edit(s,'float2 q = p - distanceToSource * motion(next, reverse);',
               'float2 q = p - distanceToSource * edgeMotion(next,reverse,-motion(p,!reverse));')
    return '#define '+mode.upper()+' 1\n'+s

@contextmanager
def methods(out,card,names):
    assert names[0]=='base' and len(set(names))==len(names)
    with ExitStack() as stack:
        dev={}
        for m in names:
            with patch.dict(os.environ,FRAYXEL_DLL=str(out/'build/Release/probe.dll')):
                g=stack.enter_context(D3D11(card,shader=SOURCE_FILE))
            assert g.embedded_shaders
            if m!='base':
                path=out/(m+'.hlsl')
                src=shader(m)
                if path.exists():assert path.read_text(encoding='utf8')==src
                else:path.write_text(src,encoding='utf8')
                swap=g.lib.fxSwapCompose
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p]
                if swap(g.handle,str(path)):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
        yield dev

if __name__=='__main__':
    with methods(Path(sys.argv[1]),1,['base','same','joint_next','verify_start','agree_next']) as dev:
        c,i,_,_,s=next(clips())
        for n in [2,4]:
            base=None
            for m,g in dev.items():
                u=pair(g,s[0],s[-1],n)
                if base is None:base=u
                if m=='same':assert np.array_equal(u,base)
                print(n,m,np.count_nonzero(u!=base),g.timing.flow_ms,g.timing.fusion_ms)
