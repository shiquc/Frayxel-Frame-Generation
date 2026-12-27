"""Combine the periodicity score with a local small-motion guard. SDR D3D11."""
from experiments.texture_period.run import *
from experiments.texture_period import run as period
import re

HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
OLD=TMP/'frayxel-period085'

def shader(name):
    if name=='period':return generate('period')
    assert name in ['local','veto']
    s=generate('period')
    mark='static float2 detailWeight;'
    s=edit(s,mark,mark+'\n'+(HERE/'local.hlsl').read_text(encoding='utf-8-sig'))
    s=edit(s,'        y[i]=s.xy;', '        if(i!=4 || dir.x!=0) observe(s);\n        y[i]=s.xy;')
    s=edit(s,'    detailWeight=localWeight(p);','''    changed=0;
    strongest=0;
    detailWeight=localWeight(p);
    isolated=changed<=6 && strongest>=9.0/255.0;''')
    if name=='veto':
        return edit(s,'    isolated=changed<=6 && strongest>=9.0/255.0;',
                    '    isolated=changed<=6 && strongest>=9.0/255.0;\n    if(isolated) detailWeight=0;')
    # Accumulate both the old score and pure luma in a single traversal.
    a=s.index('float2 patchCosts(')
    b=s.index('// A single-direction',a)
    q=s[a:b]
    q=edit(q,'float2 patchCosts','float4 splitCosts')
    q=edit(q,'float2 cost = 0;', 'float4 cost = 0;')
    q=edit(q,'cost += abs(la - lb.yx);','cost += abs(la - lb.yx).xyxy;')
    q=edit(q,'cost += detailWeight','cost.xy += detailWeight')
    s=s[:a]+q+'''float2 patchCosts(float2 center,float2 delta,float spacing) {
    return splitCosts(center,delta,spacing).xy;
}
float2 bothCosts(float2 p,float2 d,bool reverse,float spacing) {
    float4 c=splitCosts(p,d,spacing);
    return reverse ? c.yw : c.xz;
}
'''+s[b:]
    a=s.index('    float cost = patchCost(p, best, reverse, spacing);')
    b=s.index('#ifdef FX_PROBE_REUSE\n    if (runnerCost',a)
    q=s[a:b]
    q=edit(q,'float cost = patchCost(p, best, reverse, spacing);','''float2 initial=bothCosts(p,best,reverse,spacing);
    float cost=initial.x;
    float lumaCost=initial.y + strength*min(length(prior),4)*saturate(initial.y*8);
    float winnerLuma=lumaCost;
    float2 lumaMotion=0;''')
    q=edit(q,'if (cost == 0) return best;', 'if (cost == 0 || (isolated && initial.y==0)) return best;')
    k=q.index('#ifdef FX_SPARSE_GRID\n    const int radius')
    body=q[k:]
    body,count=re.subn(r'float trial = patchCost\(p, d, reverse, spacing\) \+ ([^;]+);',
                       r'''float2 terms=bothCosts(p,d,reverse,spacing);
            float2 scores=terms + (\1);
            float trial=scores.x;
            if (scores.y < lumaCost) {
                lumaCost=scores.y;
                lumaMotion=d;
            }
            if (trial < cost) winnerLuma=scores.y;''',body)
    assert count==4
    s=s[:a]+q[:k]+body+s[b:]
    return edit(s,'    return best;\n}\n#undef TRACK_RUNNER','''    if (isolated && winnerLuma > lumaCost + min(0.10,0.08*lumaCost))
        return lumaMotion;
    return best;
}
#undef TRACK_RUNNER''')

@contextmanager
def testdev(work,card,names):
    with patch.object(probe,'code',shader),patch.dict(probe.FMT,local=8,veto=8,period=8):
        with devices(work,card,names) as g:yield g

def run(work,method):
    prepare(work)
    dest=OUT/method
    dest.mkdir(exist_ok=True)
    plans={s:fixed.frozen(work/s,s) for s in STAGES}
    with ExitStack() as stack:
        dev={c:stack.enter_context(testdev(work,c,['base',method])) for c in [1,0]}
        for c,g in dev.items():
            probe.check(work,c,g)
            with patch.object(retest,'OUT',dest):retest.controls(work,c,g)
        for s in STAGES:evaluate(work,s,plans[s],dev)
        bench(work,dev,method,dest)

if __name__=='__main__':run(Path(sys.argv[1]),'local')
