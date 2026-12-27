"""Isolate source self-similarity and search-luma precision at fixed weights."""
from experiments.texture_margin.run import prepare
from experiments.texture_margin.bench import bench
from experiments.texture_pack import probe,retest
from experiments.texture_pack.probe import *
from experiments.texture_check import run as fixed
from experiments.texture_check import report as stats

HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
PRIOR=TMP/'frayxel-margin085'
source=probe.code
STAGES=['repeat','confirm','city','main']

def generate(name):
    if name=='half4':return source(name)
    assert name in ('period','direct','packed')
    s=source('half4')
    if name!='packed':
        s=edit(s,'''            float4 a = combined.SampleLevel(linearClamp, p / size, 0);
            float4 b = combined.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost += abs(a.xy - b.yx);''','''            float2 la = luma.SampleLevel(linearClamp, p / size, 0);
            float2 lb = luma.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost += abs(la - lb.yx);''')
        s=edit(s,'abs(a.zw-b.wz);','''abs(combined.SampleLevel(linearClamp,p/size,0).zw-
                    combined.SampleLevel(linearClamp,(p+delta)/size,0).wz);''')
    if name=='direct':return s
    mark='float2 patchCosts('
    s=edit(s,mark,(HERE/'period.hlsl').read_text(encoding='utf-8-sig')+'\n'+mark)
    s=edit(s,'cost += (max(size.x,size.y)>400','cost += detailWeight * (max(size.x,size.y)>400')
    mark='    nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));'
    return edit(s,mark,'    detailWeight=localWeight(p);\n'+mark)

@contextmanager
def open_dev(work,c,names):
    with patch.object(probe,'code',generate),patch.dict(probe.FMT,period=8,direct=8,packed=8):
        with devices(work,c,names) as g:yield g

def evaluate(work,stage,src,dev):
    # Reuse the frozen baseline. Re-render the first pair per window and rate
    # and verify all six reported metrics. No duplicate reference files.
    old=stats.read(PRIOR/stage/'frames.csv')
    keys='clip window start n slot card'.split()
    ref={tuple(r[k] for k in keys):r for r in old if r['method']=='base'}
    with (work/stage/'measures.csv').open('x',newline='',buffering=1) as f:
        log=table(f,' '.join(keys+['method']+stats.METRICS))
        for c,(path,mode,starts) in src.items():
            print(stage,c,flush=True)
            for start,seq in fixed.read(path,mode,starts):
                bands=[edge(r) for r in seq]
                for n in (2,4):
                    for i in range(0,32,n):
                        s=seq[i:i+n+1]
                        masks=bands[i+1:i+n]
                        motion=cv.compare(peak(s[0],s[-1]),24,cv.CMP_GT)
                        moving=[cv.bitwise_and(motion,m) for m in masks]
                        for card,gpus in dev.items():
                            for m,g in gpus.items():
                                if m=='base' and i:continue
                                u=pair(g,s[0],s[-1],n)
                                for j,r in enumerate(metrics(s,u,masks),1):
                                    r.append(round(cv.norm(s[j],u[j-1],cv.NORM_L1,moving[j-1])))
                                    key=[c,start,start+i,n,j,card]
                                    b=ref[tuple(map(str,key))]
                                    if m=='base':
                                        assert r==[int(b[k]) for k in stats.METRICS],key
                                    else:log.writerow([*key,m,*r])

def run(work):
    prepare(work)
    plans={s:fixed.frozen(work/s,s) for s in STAGES}
    with ExitStack() as stack:
        dev={c:stack.enter_context(open_dev(work,c,['base','period'])) for c in (1,0)}
        for c,g in dev.items():
            probe.check(work,c,g)
            with patch.object(retest,'OUT',OUT):retest.controls(work,c,g)
        for s in STAGES:evaluate(work,s,plans[s],dev)
        bench(work,dev,'period',OUT)

if __name__=='__main__':run(Path(sys.argv[1]))
