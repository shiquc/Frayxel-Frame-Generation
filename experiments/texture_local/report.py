"""Compare each method on the fixed v0.8.4 baselines, using exact frame keys."""
from experiments.texture_period import report as pr
from experiments.texture_check.report import *
from experiments.texture_local.run import OLD,OUT,PRIOR,TMP,patch

TARGETS={'8','faster-rockets','network-selection'}
def key(r):return tuple(r[k] for k in 'clip window start n slot card'.split())

def collect(work,stage,name='local',partial=False):
    ref=pr.collect(OLD,stage)
    if name in ('veto','outer'):ref=[r for r in ref if r['clip'] in TARGETS]
    raw=read(work/stage/'measures.csv')
    assert read(work/stage/'windows.csv')==read(OLD/stage/'windows.csv')
    assert (partial or len(raw)==len(ref)) and len(raw)<=len(ref)
    out=[]
    for a,b in zip(ref,raw):
        assert key(a)==key(b) and b['method']==name
        out.append(dict(a,method=name,**{m:(a[m][0],int(b[m])) for m in METRICS}))
    return out

def summary(rows,file,cols):
    with patch.object(pr,'OUT',OUT):return pr.summarize(rows,file,cols)

def compare(work,stage):
    data=collect(work,stage)+pr.collect(OLD,stage)
    data.extend(r for r in pr.prev.collect(PRIOR,stage) if r['method']=='margin')
    return data

def original(work):
    data=read(work/'control/games.csv')
    old=read(OLD/'control/games.csv')
    assert len(data)==len(old)==2560
    assert [r for r in data if r['method']=='base']==[r for r in old if r['method']=='base']
    out=[]
    for (card,),v in group(data,'card').items():
        for (clip,),rows in [(('all',),v),*group(v,'clip').items()]:
            a,b=group(rows,'method').values()
            assert len(a)==len(b)
            assert all(all(x[k]==y[k] for k in ('clip','start','n','slot')) for x,y in zip(a,b))
            out.append(dict(card=card,clip=clip,frames=len(a),**{m:delta(sum(int(x[m]) for x in a),
                sum(int(x[m]) for x in b)) for m in METRICS[:-1]}))
    save(OUT/'original.csv',out)

def report(work):
    original(work)
    aux=sum((compare(work,s) for s in ('repeat','confirm','city')),[])
    main=compare(work,'main')
    with patch.object(pr.prev,'OUT',OUT):pr.prev.spread(main)
    summary(main,'overall','card method')
    summary(aux,'risk','card method clip')
    for name,cols in [('games','game'),('rates','n'),('windows','clip window n')]:
        summary([r for r in main if r['method']=='local'],name,'card '+cols)
    targets=[]
    for stage in ('main','confirm','repeat'):
        r=main if stage=='main' else aux
        chosen=collect(work/'control',stage,'veto')
        wanted={key(x) for x in chosen}
        chosen+=collect(work/'outer',stage,'outer')
        v=chosen+[x for x in r if key(x) in wanted]
        assert len(v)==5*len(wanted)
        targets.extend(dict(x,sample='main' if stage=='main' else 'risk') for x in v)
    summary(targets,'targets','sample card clip method')
    summary(targets,'by_rate','sample card clip n method')
    summary([r for r in targets if r['clip']=='faster-rockets'],'belts','sample card window n method')

if __name__=='__main__':report(Path(sys.argv[1]))
