"""Apply only the experimental neighbourhood checks to the pinned lite source."""
from functools import partial
from pathlib import Path
import sys
from experiments.hudparts.build import build, edit, shader

HERE = Path(__file__).resolve().parent
FIRST = ('lite','count','pair','ring','shift')
SECOND = ('lite','motion','patch','mutual')
MODES = set(FIRST+SECOND)


def source(original, mode):
    s = shader(original,'lite')
    if mode=='lite':
        return s
    marker = 'float hudEdge(float2 position) {'
    code = '#define LOCAL_'+mode.upper()+' 1\n'+(HERE/'support.hlsl').read_text()
    s = edit(s,marker,code+'\n'+marker)
    args = 'id,delta,v' if mode in FIRST else 'id,delta,v,err,max(residual.x,residual.y)'
    return edit(s,'trust * hudEdge(float2(id))',f'trust * neighbourhood({args})')


if __name__=='__main__':
    modes = SECOND if sys.argv[3:] == ['second'] else FIRST
    build(Path(sys.argv[1]).resolve(),sys.argv[2],{m:partial(source,mode=m) for m in modes})
