from pathlib import Path
import sys,csv,collections
import numpy as np
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from inventory import read
def match(arr,**f):
    return [r for r in arr if all(r[k] in str(v).split() for k,v in f.items())]
def total(arr,key):return sum(float(x[key]) for x in arr)
def pct(a,b):return round(100*a/b,5) if b else ''
def key(r):return r['clip'],r['start'],r['n']
def summary():
    batch=read(D/'batches.csv')
    src=read(D/'source.csv')
    assert len(batch)==111 and set(map(key,batch))==set(map(key,src))
    cuts={key(r) for r in batch if r['current_cut']=='1' or r['past_cut']=='1'}
    rows=read(D/'scores.csv')
    assert len(rows)==3000 and len({tuple(r.values())[:8] for r in rows})==3000
    with (D/'summary.csv').open('w',newline='') as f,(D/'games.csv').open('w',newline='') as ff:
        wr=csv.writer(f);w=csv.writer(ff)
        wr.writerow('scope fraction method games frames coverage_bad precision extra missing sse jump win loss tie net_bad swapped_pct gained lost games_better median_game_pp min_loo_pp max_loo_pp'.split())
        w.writerow('scope fraction game frames now history shift history_minus_now'.split())
        for frac in ['0.2','0.05']:
            allr=match(rows,fraction=frac)
            scopes={'core':match(allr,group='hd test'),'4x':match(allr,n=4),'2x':match(allr,n=2),'6x':match(allr,n=6),'6x-motion':[r for r in match(allr,n=6) if key(r) not in cuts],'all':allr,'test':match(allr,group='test'),'hd':match(allr,group='hd')}
            for scope,rr in scopes.items():
                gg=sorted(set(r['game'] for r in rr))
                for g in gg:
                    a=match(rr,game=g)
                    vals=[pct(total(match(a,method=m),'hit_bad'),total(match(a,method=m),'bad')) for m in ('now','history','shift')]
                    w.writerow([scope,frac,g,len(a)//5,*vals,round(vals[1]-vals[0],5)])
                now=match(rr,method='now')
                for method in ('photo','delta','now','history','shift'):
                    a=match(rr,method=method)
                    s=lambda k:total(a,k)
                    diffs=np.array([float(r['hit_bad'])-float(v['hit_bad']) for r,v in zip(a,now)])
                    assert abs(diffs.sum()-s('gain_bad')+s('lose_bad'))<1
                    bad=np.array([float(r['bad']) for r in a]);games=np.array([r['game'] for r in a])
                    def value(mask):return 100*diffs[mask].sum()/bad[mask].sum()
                    per=np.array([value(games==g) for g in gg]);leave=np.array([value(games!=g) for g in gg])
                    wr.writerow([scope,frac,method,len(gg),len(a),pct(s('hit_bad'),s('bad')),pct(s('hit_bad'),s('selected')),*[pct(s('hit_'+k),s(k)) for k in ('extra','missing','sse','jump')],(diffs>.001).sum(),(diffs<-.001).sum(),(abs(diffs)<=.001).sum(),round(diffs.sum()),pct(s('swapped'),s('selected')),round(s('gain_bad')),round(s('lose_bad')),(per>.0001).sum(),round(np.median(per),4),round(leave.min(),4),round(leave.max(),4)])
    core=match(rows,method='photo',fraction='0.2',group='hd test')
    assert total(core,'sse')==148291885361 and total(core,'bad')==10778821
    print('verified 111 batches 300 frames 3000 score rows. cut or prior marker',cuts)
    print('raw P-A extra work (flow+one midpoint, no warmup)')
    for n in [2,4,6]:
        b=match(batch,group='hd six',n=n)
        print(n,len(b),np.median([float(r['prior_gpu_ms']) for r in b]))
if __name__=='__main__':summary()
