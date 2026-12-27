from pathlib import Path
import sys
from experiments.coarse_keep.summary import read,timing
from experiments.coarse_keep.archive import save

def stats(ref,test):
    assert len(ref)==len(test)>0
    for a,b in zip(ref,test):assert all(a[k]==b[k] for k in ['group','clip','start','n','slot'])
    def total(rows,k):return sum(int(r[k]) for r in rows)
    def gain(k):return round(100*(1-total(test,k)/total(ref,k)),5) if total(ref,k) else ''
    err=[100*(int(t['sse'])-int(r['sse']))/max(1,int(r['sse'])) for t,r in zip(test,ref)]
    worst=test[err.index(max(err))]
    return [len(test),*[gain(k) for k in ['sse','l1','area','bad','weak']],sum(x<0 for x in err),
        sum(x>0 for x in err),sum(x>1 for x in err),round(max(err),4),worst['clip'],worst['start'],worst['n'],worst['slot']]

def score(folder,card):
    old=folder.parent.parent/'frayxel-camera084'/('local' if card=='1' else 'final0')
    for name,count in [('wall',264),('game',104),('pan',42)]:
        data=read(folder/(name+'.csv'))
        ref=read(old/(name+'.csv'))
        base=[r for r in ref if r['method']=='base']
        assert len(base)==count and base==[r for r in data if r['method']=='base']
        for group in dict.fromkeys(r['group'] for r in base):
            for gap in ('*','2','4'):
                def sel(rows,mode):
                    return [r for r in rows if r['method']==mode and r['group']==group and (gap=='*' or r['n']==gap)]
                a=sel(ref,'base')
                if not a:continue
                for m in dict.fromkeys(r['method'] for r in data if r['method']!='base'):
                    for r in ['base','verify']:
                        yield [card,group,gap,r,m,*stats(sel(ref,r),sel(data,m))]

def collect(work,dest,parts):
    dest.mkdir(exist_ok=True)
    scores,ms,trace=[],[],[]
    for tag in parts:
        card,part=tag.split('/')
        path=work/part
        scores.extend(score(path,card))
        for r in read(path/'trace.csv'):
            if r['method']!='base':trace.append([card,*r.values()])
        for job in ['bench','turns']:
            if (path/(job+'.csv')).exists():ms.extend([card,job,*r] for r in timing(path/(job+'.csv')))
    save(dest,'scores','card group gap reference method frames sse_gain l1_gain area_gain bad_gain weak_gain improved worse over1 worst_pct clip start n slot',scores)
    save(dest,'trace','card i gap method expected forward5 forward4 forward3 forward2 forward1 forward0 backward0 darkest_x source_x contrast',trace)
    if ms:save(dest,'timing','card group method n delta_ms delta_pct',ms)

if __name__=='__main__':collect(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
