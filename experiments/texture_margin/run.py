"""Compare a bounded texture tie-break against frozen SDR samples."""
from experiments.texture_pack import probe, retest
from experiments.texture_check import run as fixed
from experiments.texture_pack.probe import *
import re

HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
original=probe.code

def code(name):
    if name!='margin':return original(name)
    s=original('half4')
    start=s.index('float2 patchCosts(')
    end=s.index('// A single-direction',start)
    q=s[start:end]
    q=edit(q,'float2 patchCosts','float4 splitCosts')
    q=edit(q,'float2 cost = 0;', 'float4 cost = 0;')
    q=edit(q,'cost += abs(a.xy', 'cost.xy += abs(a.xy')
    q=edit(q,'cost += (max(size.x', 'cost.zw += (max(size.x')
    wrapper="""float2 patchCosts(float2 center,float2 delta,float spacing) {
    return splitCosts(center,delta,spacing).xy;
}
"""
    s=s[:start]+q+wrapper+s[end:]
    # Keep the exact loop order, reach, displacement penalties and luma triggers.
    a=s.index('#ifdef FX_SPARSE_GRID\n    const int radius')
    b=s.index('#endif\n#ifdef FX_PROBE_REUSE',a)
    trials=s[a:b]
    trials=re.sub(r'#if defined\(FX_FLOW_COARSE\).*?#endif','',trials,flags=re.S)
    trials=trials.replace('coarsest ? 4 : ','')
    trials,k=re.subn(r'float trial = patchCost\(p, d, reverse, spacing\) \+ ([^;]+);',
                      r'float2 terms = scorePair(p,d,reverse,spacing); float trial = terms.x + \1;',trials)
    assert k==4 and trials.count('TRACK_RUNNER;')==4
    trials=trials.replace('TRACK_RUNNER;',"""if (trial + terms.y < guidedCost) {
                guidedCost = trial + terms.y;
                guidedLuma = trial;
                guided = d;
            }""")
    func=(HERE/'margin.hlsl').read_text(encoding='utf-8-sig')
    func=edit(func,'// INSERT_TRIALS',trials)
    s=edit(s,'#undef TRACK_RUNNER','#undef TRACK_RUNNER\n'+func)
    mark='nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));'
    return edit(s,mark,mark.replace('search(','limitedSearch('))

def prepare(work):
    work.mkdir()
    for stem in ['base','probe']:
        for ext in ['dll','hlsl']:
            f=stem+'.'+ext
            (work/f).hardlink_to(TMP/'frayxel-pack084'/f)

@contextmanager
def open_dev(work,c):
    with patch.object(probe,'code',code),patch.dict(probe.FMT,margin=8):
        with devices(work,c,['base','margin']) as dev:yield dev

def main(work):
    prepare(work)
    stages=['repeat','confirm','city','main']
    plans={s:fixed.frozen(work/s,s) for s in stages}
    with ExitStack() as stack:
        dev={c:stack.enter_context(open_dev(work,c)) for c in [1,0]}
        with patch.object(retest,'OUT',OUT):
            for c,g in dev.items():
                probe.check(work,c,g)
                retest.controls(work,c,g)
        for s in stages:
            print(s,flush=True)
            fixed.run(work/s,plans[s],dev)
        bench(work,dev)

if __name__=='__main__':
    from experiments.texture_margin.bench import bench
    main(Path(sys.argv[1]))
