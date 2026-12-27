"""Read only. Reconcile both candidates from the archived frames; no new rendering."""
import sys,csv
from pathlib import Path
D=Path(__file__).resolve().parent;T=D.parent
sys.path.insert(0,str(D))
from inventory import read
from experiments.texture_local.report import OLD,pr,key
from collections import defaultdict
def totals(pairs):
    a=sum(p for p,q in pairs)
    g=sum(p-q for p,q in pairs)
    return -100*g/a
def summary(w,name,card,measure):
    rows=list(measure)
    for rate in ('all','2','4'):
        picked=[r for r in rows if rate=='all' or r[2]==rate]
        frames=[pair for c,i,n,p in picked for pair in p]
        changes=[(sum(a for a,b in f),sum(b for a,b in f)) for c,i,n,f in picked]
        groups=defaultdict(list)
        for c,i,n,f in picked:groups[c]+=f
        ordered=sorted(groups,key=lambda c:sum(a-b for a,b in groups[c]),reverse=True)
        values=[(a-b) for a,b in frames]
        def outside(j):return totals([f for c in ordered[j:] for f in groups[c]])
        def share(j):return 100*sum(sum(a-b for a,b in groups[c]) for c in ordered[:j])/sum(values)
        rose=[(a,b) for a,b in frames if b>a]
        count=sum(any(b>a for a,b in f) for c,i,n,f in picked)
        hidden=sum(any(b>a for a,b in f) and sum(a-b for a,b in f)>0 for c,i,n,f in picked)
        print(name,card,rate,'delta',round(totals(frames),5),'clips',len(groups),'top',ordered[:3],round(share(3),2),'excl',round(outside(3),5),'worse batch including hidden',count,'hidden',hidden,'frames up',len(rose))
        w.writerow([name,card,rate,len(frames),len(changes),sum(a>b for a,b in changes),sum(a==b for a,b in changes),sum(a<b for a,b in changes),len(rose),sum(b>1.01*a for a,b in frames),count,hidden,max((100*(b-a)/a for a,b in frames if a),default=0),totals(frames),' '.join(ordered[:3]),share(1),share(3),outside(1),outside(3)])
    return totals([pair for c,i,n,p in rows for pair in p])
def main():
    folder=T/'frayxel-recheck084/full'
    live={'old','new','motion','control','fast','quiet'}
    allrows=read(folder/'quality.csv')
    ids=lambda r:(r['clip'],r['center'],r['group'],r['n'],r['card'])
    phases=defaultdict(list)
    for r in read(folder/'phases.csv'):
        if r['method']=='agree' and r['group'] in live:phases[ids(r)].append((int(r['sse0']),int(r['sse'])))
    # Full-frame baseline for every slot of an unchanged batch is not needed for the sums.
    base={ids(r):int(r['sse']) for r in allrows if r['group'] in live and r['method']=='base'}
    coarse=defaultdict(list)
    for r in allrows:
        if r['method']!='agree' or r['group'] not in live:continue
        k=ids(r);n=int(r['n'])
        x=phases[k] or [(base[k],base[k])]+[(0,0)]*(n-2)
        assert len(x)==n-1 and sum(a for a,b in x)==base[k] and sum(b for a,b in x)==int(r['sse'])
        coarse[r['card']].append((r['clip'],r['center'],r['n'],x))
    outer=T/'frayxel-local085/outer'
    candidates=[]
    for name in ('','card0','card1'):candidates+=read(outer/name/'main/measures.csv')
    items={key(r):r for r in candidates}
    assert len(items)==len(candidates)==6880
    texture=defaultdict(lambda:defaultdict(list))
    for r in pr.collect(OLD,'main'):
        v=items.pop(key(r));assert v['method']=='outer'
        texture[r['card']][r['clip'],r['window']+'-'+r['start'],r['n']].append((int(r['sse'][0]),int(v['sse'])))
    assert not items
    with (D/'archive.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow('method card n frames batches wins ties losses worse_frames over_1pct_frames batches_with_worse_frame winning_batches_with_worse_frame worst_frame_pct sse_delta_pct top_clips share_top1_net_pct share_top3_net_pct without_top1_pct without_top3_pct'.split())
        for card in ('1','0'):
            assert len(coarse[card])==575
            delta=summary(w,'agree',card,coarse[card])
            assert abs(delta-{'1':-.752538,'0':-.763051}[card])<.00001
            tex=[(*k,x) for k,x in texture[card].items()]
            assert len(tex)==2064
            delta=summary(w,'outer',card,tex)
            assert abs(delta-{'1':-.153957,'0':-.146921}[card])<.00001
if __name__=='__main__':main()
