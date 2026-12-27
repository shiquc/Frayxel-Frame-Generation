"""Only the search pass is substituted. Keep all phases and output shaders unchanged."""
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
from experiments.camera_turn import run as cam
from experiments.coarse_keep import run as old
from experiments.flow12.build import edit
import sys

def shader(name):
    options={'coarse':(100,200,False),'middle':(200,400,False),'wide':(200,400,True)}
    if name=='verify':return original('verify')
    if name in ('flat','soft'):
        s=contour('clean')
        s=edit(s,'    float limit=raw*0.85-0.025;',
                 '    float limit=raw<0.45 ? raw*0.96-0.008 : raw*0.85-0.025;')
        if name=='flat':
            s=edit(s,'if (match>0.6 && match>0.50*raw) return best;', 'if (match>0.40) return best;')
        return s
    if name in ('ridge','dual','mix','link','clean','fill'):
        return contour(name)
    lo,hi,wide=options[name]
    s=original('verify')
    local=Path(__file__).with_name('local.hlsl').read_text(encoding='utf-8-sig')
    marker='float2 checkYaw('
    s=edit(s,marker,local+'\n'+marker)
    s=edit(s,'return checkYaw(p,reverse,best,cost,spacing,yaw);','return localFix(p,reverse,best,cost,spacing,yaw);')
    s=edit(s,'extent>100 && extent<=200',f'extent>{lo} && extent<={hi}')
    return ('#define BAND 1\n' if wide else '')+s

original=cam.shader

def contour(name):
    s=original('verify')
    ridge=Path(__file__).with_name('ridge.hlsl').read_text(encoding='utf-8-sig')
    mark='#ifdef FX_PROBE_REUSE\n// Keep'
    s=edit(s,mark,ridge+'\n'+mark)
    s=edit(s,'return checkYaw(p,reverse,best,cost,spacing,yaw);',
           'return contourFix(p,reverse,best,cost,spacing,yaw);')
    if name!='ridge':
        fit=s[s.index('float fitYaw('):s.index('float2 checkYaw(')]
        variant='#define BAND 1\n'+fit.replace('fitYaw','wideFit')+'\n#undef BAND\n'
        s=edit(s,'float2 checkYaw(',variant+'float2 checkYaw(')
        s=edit(s,'if (!coarsest && extent>100 && extent<=200) yaw=fitYaw(lane);','''if (!coarsest && extent>100 && extent<=200) {
        yaw=fitYaw(lane);
        GroupMemoryBarrierWithGroupSync();
        float extra=wideFit(lane);
        if (yaw==0) yaw=extra;
    }''')
    if name in ('link','clean','fill'):
        mark='    if (edge<0.026 || raw<0.19) return best;'
        s=edit(s,mark,'')
        s=edit(s,'    return corrected;',"""    if (all(corrected==best)) return best;
    float match=patchCost(p,corrected,reverse,spacing);
    // Allow smooth neighbours around an edge to move with it. A noisy
    // patch needs a strong local advantage as well as a low absolute error.
#ifdef CLEAN
    if (match>0.6 && match>0.50*raw) return best;
#elif defined(LINK)
    if (match>1.25 && match>0.70*raw) return best;
#endif
    return corrected;""")
        s='#define '+name.upper()+' 1\n'+s
        if name=='fill':
            s=edit(s,'    float limit=raw*0.85-0.025;',
                     '    float limit=raw<0.45 ? raw*0.96-0.008 : raw*0.85-0.025;')
    if name=='mix':
        s=edit(s,'    if (edge<0.026 || raw<0.19) return best;','''    if (edge<0.026 || raw<0.19) return best;
    if (edge<0.08 || raw<0.4) return localFix(p,reverse,best,cost,spacing,yaw);''')
        local=Path(__file__).with_name('local.hlsl').read_text(encoding='utf-8-sig')
        s=edit(s,'float2 contourFix(',local+'\nfloat2 contourFix(')
    return s

@contextmanager
def devices(work,card,names):
    with patch.object(cam,'shader',shader),cam.devices(work,card,names) as g:
        yield g

if __name__=='__main__':
    with patch.object(old,'devices',devices):
        old.main()
