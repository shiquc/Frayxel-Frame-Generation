"""Finish the outer variant on the rest of the registered windows without duplicates."""
from experiments.texture_local.outer import *
from experiments.texture_local.report import TARGETS,collect,key,group,score,summary,pr,delta

def extend(root,card):
    work=root/'outer'
    part=work/('card'+str(card))
    part.mkdir()
    with patch.object(probe,'code',outer),patch.dict(probe.FMT,outer=8),devices(work,card,['base','outer']) as gpu:
        probe.check(work,card,gpu)
        dest=OUT/'outer'
        dest.mkdir(exist_ok=True)
        with patch.object(retest,'OUT',dest):retest.controls(part,card,gpu)
        for stage in ['confirm','city','main']:
            src=fixed.frozen(part/stage,stage)
            subset={c:v for c,v in src.items() if c not in TARGETS}
            evaluate(part,stage,subset,{card:gpu})
        games(part,{card:gpu})

def combine(root):
    work=root/'outer'
    full=[]
    extra=[]
    for stage in STAGES:
        ref=collect(root,stage)
        raw=[] if stage=='city' else stats.read(work/stage/'measures.csv')
        if stage!='repeat':
            for card in '10':raw+=stats.read(work/('card'+card)/stage/'measures.csv')
        rows={key(r):r for r in raw}
        assert len(rows)==len(raw)==len(ref)
        for r in ref:
            v=rows[key(r)]
            assert v['method']=='outer'
            t=dict(r,method='outer',**{m:(r[m][0],int(v[m])) for m in stats.METRICS})
            (full if stage=='main' else extra).append(t)
    assert len(full)==6880 and len(extra)==1760
    summary(full,'outer/games','card game')
    summary(full,'outer/clips','card game clip')
    summary(full,'outer/rates','card n')
    summary(full,'outer/windows','card clip window n')
    summary(extra,'outer/risk','card clip')
    sample=full+collect(root,'main')+pr.collect(OLD,'main')
    summary(sample,'outer/comparison','card method')
    with patch.object(pr.prev,'OUT',OUT/'outer'):pr.prev.spread(sample)
    # Compare like-for-like frames against the previous periodicity method.
    # Report the net number of large losses, as well as new and resolved ones.
    changes=[]
    for (card,clip),g in group(sample,'card clip').items():
        table_by_method={k[0]:{key(x):x for x in rows} for k,rows in group(g,'method').items()}
        previous=table_by_method['period']
        for m in ['outer','local']:
            current=table_by_method[m]
            assert current.keys()==previous.keys()
            def losses(data):
                return {k for k,r in data.items() if r['sse'][1]*100>r['sse'][0]*101}
            before=losses(previous)
            after=losses(current)
            def gains(data):
                return {k for k,r in data.items() if r['sse'][1]*100<r['sse'][0]*99}
            old_gain=gains(previous)
            new_gain=gains(current)
            changes.append(dict(card=card,clip=clip,method=m,before=len(before),after=len(after),
                                gains_before=len(old_gain),gains_after=len(new_gain),
                                removed_gains=len(old_gain-new_gain),new_gains=len(new_gain-old_gain),
                                resolved=len(before-after),new=len(after-before),persistent=len(after&before)))
    stats.save(OUT/'outer/transitions.csv',changes)
    out=[]
    for c in '10':
        rows=stats.read(work/('card'+c)/'games.csv')
        assert len(rows)==1280
        assert [r for r in rows if r['method']=='base']==[r for r in stats.read(OLD/'control/games.csv') if r['card']==c and r['method']=='base']
        for (clip,),v in [(('all',),rows),*group(rows,'clip').items()]:
            a,b=group(v,'method').values()
            assert len(a)==len(b) and all(all(x[k]==y[k] for k in ['clip','start','slot','n']) for x,y in zip(a,b))
            out.append(dict(card=c,clip=clip,frames=len(a),**{m:delta(sum(int(x[m]) for x in a),sum(int(x[m]) for x in b)) for m in stats.METRICS[:-1]}))
    stats.save(OUT/'outer/original.csv',out)

if __name__=='__main__':
    if len(sys.argv)==3:extend(Path(sys.argv[1]),int(sys.argv[2]))
    else:combine(Path(sys.argv[1]))
