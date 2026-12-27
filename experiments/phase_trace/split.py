"""Isolate geometry time from RGB mixing time. Uses real middle frames only for evaluation."""
from experiments.phase_trace.run import crop
from experiments.phase_trace.probe import *

def separate():
    # modes 21..29 change geometry, 31..39 change mixing, 41..49 change both.
    src=SOURCE_FILE.read_text(encoding='utf8')
    src=edit(src,'Candidate warp(float2 p, bool reverse) {','''float2 selectedPhase(bool geometry) {
#ifdef FX_TIMED_PAIR
    uint value=uint(weights[0].z);
    if (value>=20 && (value>=40 || (value<30)==geometry)) {
        float t=(value%10)*.05;
        return PHASE.x<.5 ? float2(t,1-t) : float2(1-t,t);
    }
#endif
    return PHASE;
}
Candidate warp(float2 p, bool reverse) {''')
    for before,after in [
        ('float distanceToSource = reverse ? PHASE.y : PHASE.x;',
         'float distanceToSource = reverse ? selectedPhase(true).y : selectedPhase(true).x;'),
        ('float other = reverse ? PHASE.x : PHASE.y;',
         'float other = reverse ? selectedPhase(true).x : selectedPhase(true).y;'),
        ('raw = left * PHASE.y + right * PHASE.x;', 'raw = left * selectedPhase(false).y + right * selectedPhase(false).x;'),
        ('float3 rgb = a.rgb * PHASE.y + b.rgb * PHASE.x;',
         'float3 rgb = a.rgb * selectedPhase(false).y + b.rgb * selectedPhase(false).x;'),
        ('bias *= 2 * min(PHASE.x, PHASE.y);','bias *= 2 * min(selectedPhase(false).x, selectedPhase(false).y);'),
        ('PHASE.x * (a.opposite - id) + PHASE.y * (b.opposite - id)',
         'selectedPhase(true).x * (a.opposite - id) + selectedPhase(true).y * (b.opposite - id)')]:
        src=edit(src,before,after)
    return src

def test(work):
    selected={FOCUS:1,('v10035','80','motion'):3,('p131371','1132','motion'):4}
    with methods(work,1,['base','agree']) as dev,(work/'split.csv').open('x',newline='') as f:
        log=table(f,'clip center group method slot phase mode sse crop')
        path=work/'split.hlsl'
        path.write_text(separate(),encoding='utf8')
        for g in dev.values():
            swap=g.lib.fxSwapCompose
            swap.argtypes=[ct.c_void_p,ct.c_wchar_p]
            if swap(g.handle,str(path)):raise RuntimeError(g.lib.fxLastError())
        for k,s in scenes():
            if k not in selected:continue
            t=selected[k]
            i=3 if t==4 else 1
            for m,g in dev.items():
                hook=g.lib.fxStage
                hook.argtypes=[ct.c_void_p,ct.c_int]
                hook.restype=None
                for code,name in enumerate(['nominal','geometry','mix','both'],1):
                    hook(g.handle,0 if code==1 else code*10+t)
                    u=pair(g,s[0],s[4],4)[i-1]
                    if code==1:grid=flow_grid(g,s[0].shape,0)
                    else:assert np.array_equal(grid,flow_grid(g,s[0].shape,0))
                    log.writerow([*k,m,i,(t if i==1 else 20-t)*5,name,sse(u,s[i]),
                                  sse(crop(u),crop(s[i])) if k==FOCUS else ''])
                    if k==FOCUS:rgbwrite(work/f'{m}_{name}.png',crop(u))
            if k==FOCUS:break

if __name__=='__main__':test(Path(sys.argv[1]))
