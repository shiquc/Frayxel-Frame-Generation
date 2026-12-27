import sys
from pathlib import Path
from experiments.coarse_keep.summary import read
from experiments.coarse_keep.archive import save

def gain(rows,a,b):
    total=sum(int(r[a]) for r in rows)
    return round(100*(1-sum(int(r[b]) for r in rows)/total),5) if total else ''

def report(out,dest):
    rows=read(out/'pairs.csv')
    picks=read(out/'picks.csv')
    assert len(rows)==len(picks)*8==1600
    assert len({(r['clip'],r['center'],r['n'],r['slot'],r['card']) for r in rows})==len(rows)
    dest.mkdir(exist_ok=True)
    scores=[]
    for card in ('1','0'):
        data=[r for r in rows if r['card']==card]
        for c in ['all','motion','control','2x','4x',*dict.fromkeys(r['clip'] for r in data)]:
            items=[r for r in data if c in ('all',r['clip'],r['group'],r['n']+'x')]
            errors=[100*(int(r['flat'])-int(r['base']))/max(1,int(r['base'])) for r in items]
            def tag(v):
                r=items[errors.index(v)]
                return r['clip']+'-'+r['center']+'-'+r['n']+'-'+r['slot']
            scores.append([card,c,len(items),sum(int(r['diff'])>0 for r in items),
                sum(v<0 for v in errors),sum(v>0 for v in errors),sum(v<-1 for v in errors),sum(v>1 for v in errors),
                gain(items,'base','flat'),gain(items,'l1_base','l1_flat'),round(-min(errors),4),tag(min(errors)),round(max(errors),4),tag(max(errors))])
    save(dest,'summary','card group frames changed improved worse better1 worse1 gain l1_gain best_pct best worst_pct worst',scores)
    for name in ('picks','inputs'):
        data=read(out/(name+'.csv'))
        save(dest,name,' '.join(data[0].keys()),[r.values() for r in data])

if __name__=='__main__':report(Path(sys.argv[1]),Path(sys.argv[2]))
