from pathlib import Path
from lab import D,SRC
import difflib
def shader(name):
    orig=SRC.read_text(encoding='utf8')
    if name=='base':return orig
    s=orig
    before='#if defined(FX_FLOW_ONLY) && !defined(FX_HALF_FLOW) && !defined(FX_PACK_RGB) && !defined(FX_GROUP_FALLBACK)'
    hook='    PHASE = weights[30].yz;\n    outputImage[id] = composeColor(id);'
    assert s.count(before)==s.count(hook)==1
    cond='#if defined(FX_TIMED_PAIR) && defined(FX_FIXED_EDGES) && !defined(FX_CUSTOM_PHASES) && !defined(FX_PACK_RGB) && !defined(FX_GROUP_FALLBACK)'
    s=s.replace(before,cond+'\n#define FX_REUSE_ZERO 1\n#endif\n'+before+' && !defined(FX_REUSE_ZERO)')
    code={'reuse':'branch.hlsl','guard':'guard.hlsl'}[name]
    s=s.replace(hook,(D/code).read_text(encoding='utf8').strip()+'\n'+hook)
    (D/(name+'.diff')).write_text(''.join(difflib.unified_diff(orig.splitlines(True),s.splitlines(True),'a/frayxel/midpoint.hlsl','b/frayxel/midpoint.hlsl')),encoding='utf8')
    return s
