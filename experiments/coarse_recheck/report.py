"""Report paired changes. Only count each unique pair once per device and method."""
from experiments.coarse_recheck.probe import *
from experiments.coarse_adapt.report import paired

DEST=HERE/'results'
REAL={'new','old','motion','control','fast','quiet'}
def index(r):
    return (r['card'],*key(r),r['method'])

def quality(work):
    dst=DEST
    dst.mkdir(exist_ok=True)
    screen=load(work/'screen','quality')
    raw=load(work/'full','quality')
    assert len(raw)==815*8==len({index(r) for r in raw})
    assert len(screen)==88*5
    lookup={index(r):r for r in raw}
    for r in screen:
        if r['method'] in ('base','guard','both'):assert lookup[index(r)]==r
    columns='method batches win tie loss sse l1 edge temporal bad best best_clip best_center worst worst_clip worst_center without_best cells fix harm'
    result=[]
    gains=[]
    for (card,),d in groups(raw,'card'):
        for group in ['all','holdout','original','pan','new','old','motion','control','fast','quiet','brick','fence','pattern','shift']:
            names={'all':REAL,'holdout':{'new','old'},'original':{'motion','control'},'pan':{'fast','quiet'}}.get(group,{group})
            q=[r for r in d if r['group'] in names]
            for n in (['all','2','4'] if group in ['all','holdout','motion','new','old'] else ['all']):
                rows=[r for r in q if n=='all' or r['n']==n]
                for row,g in paired(rows,['sse','l1','edge','temporal','bad']):
                    result.append([card,group,n,*row,total(g,'cells'),total(g,'fix'),total(g,'harm')])
        for r in d:
            if not int(r['cells']) or r['group']=='shift':continue
            b=lookup[(*index(r)[:-1],'base')]
            gains.append([card,*key(r),r['method'],r['cells'],*[change(int(r[k]),int(b[k])) for k in ['sse','l1','edge','temporal','bad']],r['fix'],r['harm']])
    save(dst,'summary','card group n '+columns,result)
    save(dst,'changed','card clip center group n method cells sse l1 edge temporal bad fix harm',gains)
    ablation=[]
    for k,g in groups(screen,'group'):
        for row,data in paired(g,['sse','l1','edge','temporal','bad']):
            ablation.append([*k,*row,total(data,'cells'),total(data,'fix'),total(data,'harm')])
    save(dst,'screen','group '+columns,ablation)
    cases=[]
    for r in screen:
        if r['group']=='shift' or r['method']=='base':continue
        base=lookup[(*index(r)[:-1],'base')]
        cases.append([*key(r),r['method'],r['cells'],change(int(r['sse']),int(base['sse']))])
    save(dst,'separate','clip center group n method cells sse',cases)
    phases=load(work/'full','phases')
    expected={index(r) for r in raw if int(r['cells'])}
    assert {index(r) for r in phases}==expected
    for k,g in groups(phases,'card clip center group n method'):
        row=lookup[k]
        assert len(g)==int(row['n'])-1 and total(g,'sse')==int(row['sse'])
        assert total(g,'sse0')==int(lookup[(*k[:-1],'base')]['sse'])
    details=[]
    for (card,m),g in groups([r for r in phases if r['group'] in REAL],'card method'):
        for r in g:
            b=lookup[(*index(r)[:-1],'base')]
            current=lookup[index(r)]
            if int(r['sse'])<=int(r['sse0']):continue
            details.append([card,m,*key(r),r['slot'],change(int(r['sse']),int(r['sse0'])),change(int(current['sse']),int(b['sse']))])
    save(dst,'losses','card method clip center group n slot sse batch_sse',details)

def extra(work):
    result=[]
    detail=[]
    for card in [1,0]:
        data=load(work/'perf',f'extra-{card}')
        assert len(data)==432==len({index(r) for r in data})
        base={key(r):r for r in data if r['method']=='base'}
        for (group,),q in groups(data,'group'):
            for row,g in paired(q,['sse']):
                result.append([card,group,*row,total(g,'cells'),total(g,'cut')])
        for r in data:
            if int(r['cells']):
                b=base[key(r)]
                detail.append([card,*key(r),r['method'],r['cells'],change(int(r['sse']),int(b['sse'])),r['sse'],b['sse']])
    save(DEST,'extra','card group method batches win tie loss sse best best_clip best_center worst worst_clip worst_center without_best cells cuts',result)
    save(DEST,'extra_cases','card clip center group n method cells sse_pct sse sse0',detail)

def time(work):
    totals=[]
    detail=[]
    for card in [1,0]:
        data=load(work/'perf',f'time-{card}')
        assert len(data)==7*2*4*27
        for (n,),q in groups(data,'n'):
            for label in ['normal','active']:
                rows=[r for r in q if (r['case'] in ('turn','fast','flash'))==(label=='active')]
                ms={}
                for (m,),g in groups(rows,'method'):
                    stats=[]
                    for (case,),x in groups(g,'case'):
                        assert len(x)==27
                        a=np.array([[float(r['flow']),float(r['compose'])] for r in x])
                        median,p95=np.percentile(a.sum(1),[50,95])
                        stats.append(median)
                        detail.append([card,n,case,m,round(median,6),round(p95,6),round(float(np.median(a[:,0])),6)])
                    ms[m]=np.array(stats)
                for name,v in ms.items():
                    ref=ms['base']
                    totals.append([card,n,label,name,*np.round([np.median(v),np.median(v-ref),100*np.median(v/ref-1),np.median(v-ms['guard'])],6)])
    save(DEST,'timing','card n case method median_ms p95_ms flow_ms',detail)
    save(DEST,'speed','card n set method median_ms delta_ms delta_pct over_guard_ms',totals)

if __name__=='__main__':
    p=Path(sys.argv[1])
    quality(p)
    extra(p)
    time(p)
