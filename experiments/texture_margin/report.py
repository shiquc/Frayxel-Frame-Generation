"""Validate per-frame reference metrics before pairing separate runs."""
from experiments.texture_check.report import *
from experiments.texture_margin.run import OUT,TMP
PRIOR=TMP/'frayxel-expand085'
PACK=TMP/'frayxel-pack084'

def collect(work,stage):
    test=work/stage
    old=PRIOR if stage=='main' else PRIOR/stage
    plan=read(test/'windows.csv')
    assert plan==read(old/'windows.csv')
    tags='clip window start n slot card'.split()
    def key(r):return tuple(r[k] for k in tags)
    expected={(r['clip'],r['window'],str(i),str(n),str(j),c)
              for r in plan for n in (2,4) for j in range(1,n) for c in '01'
              for i in range(int(r['window']),int(r['window'])+32,n)}
    new=merge(test,'margin')
    ref=(merge(old,source=old/'1')+merge(old,source=old/'0')) if stage=='repeat' else merge(old)
    assert len(read(test/'frames.csv'))==len(expected)*2
    assert len(new)==len(ref)==len(expected)
    assert {key(r) for r in new}=={key(r) for r in ref}==expected
    baseline={key(r):r for r in ref}
    for r in new:
        assert all(r[m][0]==baseline[key(r)][m][0] for m in METRICS)
    return new+ref

def summarize(rows,name,cols):
    out=[]
    for k,v in sorted(group(rows,cols).items()):
        out.append(dict(zip(cols.split(),k),**score(v)))
    save(OUT/(name+'.csv'),out)
    return out

def original(work):
    def rows(path,name):
        raw=read(path/'games.csv')
        return [r for r in raw if r['method']==name]
    ref=rows(PACK/'four','base')
    assert ref==rows(work/'original','base') and len(ref)==1280
    out=[]
    for path,m in [(PACK/'four','half4'),(work/'original','margin')]:
        exp=rows(path,m)
        assert len(exp)==len(ref)
        for x,y in zip(ref,exp):
            keys='clip start n slot card'.split()
            assert all(x[k]==y[k] for k in keys)
            out.append(dict({k:x[k] for k in keys},method=m,**{k:(int(x[k]),int(y[k])) for k in METRICS[:-1]}))
    tab=[]
    for cols in ('card method','card method clip'):
        for key,v in sorted(group(out,cols).items()):
            batches=group(v,'clip start n')
            wins=[sum(r['sse'][1]-r['sse'][0] for r in batch) for batch in batches.values()]
            pct=[delta(*r['sse']) for r in v]
            tab.append({'clip':'all',**dict(zip(cols.split(),key))})
            tab[-1].update(frames=len(v),win=sum(x<0 for x in wins),loss=sum(x>0 for x in wins),
                tie=wins.count(0),better1=sum(x<-1 for x in pct),worse1=sum(x>1 for x in pct),
                **{m:delta(sum(r[m][0] for r in v),sum(r[m][1] for r in v)) for m in METRICS[:-1]})
    save(OUT/'original.csv',tab)

def stress(work):
    out=[]
    for card in '10':
        def series(path,m):
            return {(r['kind'],r['seed'],r['dx'],r['dy']):int(r['sse'])
                    for r in read(path/f'stress{card}.csv') if r['method']==m}
        base=series(work,'base')
        assert base==series(PACK,'base')==series(work/'original/control','base') ==series(work/'precise','base') and len(base)==36
        runs={'plain':series(work/'original/control','plain'),'half4':series(PACK,'half4'),'margin':series(work,'margin'),'precise':series(work/'precise','precise')}
        for kind in ('checker','blocks'):
            for dx,dy in [('all','all')]+sorted({k[2:] for k in base}):
                keys=[k for k in base if k[0]==kind and (dx=='all' or k[2:]==(dx,dy))]
                out.append(dict(card=card,kind=kind,dx=dx,dy=dy,
                    **{m:delta(sum(base[k] for k in keys),sum(v[k] for k in keys)) for m,v in runs.items()}))
    save(OUT/'grid.csv',out)

def diagnostics(work):
    result=[]
    for stage in ['repeat','confirm']:
        run=merge(work/'precise'/stage,'precise')
        ref=collect(work,stage)
        if stage=='confirm':ref=[r for r in ref if r['clip']=='8']
        std=[r for r in ref if r['method']=='margin']
        assert len(run)==len(std)
        for r,b in zip(run,std):
            assert all(r[k]==b[k] for k in ('clip','start','n','slot','card'))
            assert all(r[m][0]==b[m][0] for m in METRICS)
        result.extend(ref+run)
    summarize(result,'precision','card method clip n')
    save(OUT/'crops.csv',read(work/'crops/crops.csv'))

def spread(data):
    out=[]
    for (card,m),v in sorted(group(data,'card method').items()):
        games=[score(g)['sse'] for g in group(v,'game').values()]
        clips=[score(g)['sse'] for g in group(v,'clip').values()]
        windows=[score(g)['sse'] for g in group(v,'clip window').values()]
        win=sum(x<0 for x in games)
        out.append(dict(card=card,method=m,games=len(games),game_win=win,
            game_tie=games.count(0),game_loss=len(games)-win-games.count(0),
            game_win01=sum(x<-.1 for x in games),game_loss01=sum(x>.1 for x in games),
            clip_win=sum(x<0 for x in clips),window_win=sum(x<0 for x in windows),
            median_game=sorted(games)[len(games)//2]))
    save(OUT/'spread.csv',out)

def main(work):
    aux=sum((collect(work,s) for s in ['repeat','confirm','city']),[])
    summarize(aux,'risk','card method clip')
    summarize(aux,'risk_rates','card method clip n')
    original(work)
    stress(work)
    diagnostics(work)
    data=collect(work,'main')
    spread(data)
    print(summarize(data,'overall','card method'))
    for file,cols in [('rates','n'),('games','game'),('clips','game clip'),('windows','clip window n')]:
        summarize(data,file,'card method '+cols)

if __name__=='__main__':main(Path(sys.argv[1]))
