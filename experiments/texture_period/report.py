"""Pair identical input windows and verify completeness before comparing."""
from experiments.texture_check.report import *
from experiments.texture_margin import report as prev
from experiments.texture_period.run import OUT,PRIOR,TMP,patch

def collect(work,stage,name='period',partial=False):
    orig=prev.collect(PRIOR,stage)
    raw=read(work/stage/'measures.csv')
    slots='clip window start n slot card'.split()
    def key(r):return tuple(r[k] for k in slots)
    base={key(r):r for r in orig if r['method']=='margin'}
    if stage=='confirm' and name!='period':base={k:r for k,r in base.items() if r['clip']=='8'}
    rows=[]
    for r in raw:
        if r['method']!=name:continue
        z=base[key(r)]
        rows.append(dict(z,method=name,**{m:(z[m][0],int(r[m])) for m in METRICS}))
    if not partial:
        assert len(base)==len(rows) and set(base)=={key(r) for r in rows}
    return rows

def summarize(rows,file,cols):
    with patch.object(prev,'OUT',OUT):return prev.summarize(rows,file,cols)

def original(work):
    new=read(work/'control/games.csv')
    base=read(PRIOR/'original/games.csv')
    assert len(new)==len(base)==2560
    assert [r for r in new if r['method']=='base']==[r for r in base if r['method']=='base']
    games=[]
    for (c,),v in group(new,'card').items():
        for clip,g in [(('all',),v),*group(v,'clip').items()]:
            a=[r for r in g if r['method']=='base']
            b=[r for r in g if r['method']=='period']
            assert len(a)==len(b)
            assert all(all(x[k]==y[k] for k in ('clip','start','n','slot')) for x,y in zip(a,b))
            games.append(dict(card=c,clip=clip[0],frames=len(a),
                **{m:delta(sum(int(r[m]) for r in a),sum(int(r[m]) for r in b)) for m in METRICS[:-1]}))
    save(OUT/'original.csv',games)

def patterns(work):
    raw=read(work/'control/pattern.csv')
    for c in '10':
        for r in read(work/f'stress{c}.csv'):
            if r['method']=='period':
                raw.append(dict(r,card=c,period=r['seed']))
    out=[]
    for (c,kind),v in group(raw,'card kind').items():
        def key(r):return tuple(r[k] for k in ['period','dx','dy'])
        base={key(r):int(r['sse']) for r in v if r['method']=='base'}
        assert len(base)==(48 if kind in ('fence','brick') else 18)
        for (m,),g in group(v,'method').items():
            if m=='base':continue
            assert {key(r) for r in g}==set(base) and len(g)==len(base)
            diff=[int(r['sse'])-base[key(r)] for r in g]
            out.append(dict(card=c,kind=kind,method=m,sse=delta(sum(base.values()),sum(int(r['sse']) for r in g)),
                win=sum(x<0 for x in diff),tie=diff.count(0),loss=sum(x>0 for x in diff),
                zero_to_loss=sum(base[key(r)]==0 and int(r['sse'])>0 for r in g),
                worst_nonzero=max((delta(base[key(r)],int(r['sse'])) for r in g if base[key(r)]),default=None)))
    save(OUT/'patterns.csv',out)

def matched(work,cur,risk):
    # Show all five belt windows separately, never pool the risk set with the main cohort.
    rows=[]
    for stage,meas in [('main',cur),('repeat',risk)]:
        data=[r for r in meas+prev.collect(PRIOR,stage) if r['clip']=='faster-rockets']
        for key,g in sorted(group(data,'card method window n').items()):
            rows.append(dict(stage=stage,**dict(zip('card method window n'.split(),key)),**score(g)))
    save(OUT/'belts.csv',rows)
    for c in '10':
        base=read(work/f'stress{c}.csv')
        assert len(base)==72
        raw=read(work/'control/pattern.csv')
        a={(r['kind'],r['seed'],r['dx'],r['dy']):r['sse'] for r in base if r['method']=='base'}
        b={(r['kind'],r['period'],r['dx'],r['dy']):r['sse'] for r in raw
           if r['method']=='base' and r['card']==c and r['kind'] in ('blocks','checker')}
        assert a==b and len(a)==36

def report(work):
    risk=sum([collect(work,s) for s in ('repeat','confirm','city')],[])
    summarize(risk,'risk','card clip')
    summarize(risk,'risk_rates','card clip n')
    ex=[r for r in risk if r['clip'] in ('8','faster-rockets','network-selection')]
    for s in ('repeat','confirm'):
        for m in ('packed','direct'):ex.extend(collect(work/'control',s,m))
    summarize(ex,'ablation','card method clip n')
    original(work)
    patterns(work)
    cur=collect(work,'main')
    matched(work,cur,risk)
    prevs=prev.collect(PRIOR,'main')
    with patch.object(prev,'OUT',OUT):prev.spread(cur+prevs)
    print(summarize(cur+prevs,'overall','card method'))
    for file,cols in [('rates','n'),('games','game'),('clips','game clip'),('windows','clip window n')]:
        summarize(cur,file,'card '+cols)
if __name__=='__main__':report(Path(sys.argv[1]))
