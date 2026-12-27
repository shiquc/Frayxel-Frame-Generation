"""Verify prior measurements and aggregate each input and each GPU separately."""
from experiments.texture_pack.probe import *
from experiments.texture_pyramid import report as prior_report

OUT=DIR/'results'
OLD=TMP/'frayxel-texture084/layers'

def performance(work,dest,names,rounds=28):
    data=load(work,'timing')
    assert len(data)==4*2*2*len(names)*rounds
    detail=[]
    summary=[]
    for (card,n),rows in groups(data,'card n'):
        times={}
        for (clip,m),q in groups(rows,'clip method'):
            assert sorted(int(r['iteration']) for r in q)==list(range(rounds))
            v=np.array([[float(r['flow']),float(r['compose'])] for r in q])
            total_ms=v.sum(1)
            times[clip,m]=(np.median(total_ms),np.percentile(total_ms,95),np.median(v[:,0]),np.median(v[:,1]))
        for m in names:
            vals=[]
            for c in sorted({r['clip'] for r in rows}):
                x,p95,f,g=times[c,m]
                base=times[c,'base'][0]
                old=times[c,'lower'][0]
                v=[x,p95,f,g,x-base,100*(x/base-1),x-old,100*(x/old-1)]
                detail.append([card,n,c,m,*np.round(v,6)])
                vals.append(v)
            assert len(vals)==4
            row=[card,n,m,*np.round(np.median(vals,axis=0),6)]
            summary.append(row)
            print(*row)
    cols='method median_ms p95_ms flow_ms compose_ms over_base_ms over_base_pct over_lower_ms over_lower_pct'
    save(dest,'timing','card n clip '+cols,detail)
    save(dest,'speed','card n '+cols,summary)

def quality(work,dest,names):
    data=load(work,'games')
    def shared(rows):
        return [r for r in rows if r['method'] in ('base','lower')]
    common=shared(data)
    assert len(common)==2560 and shared(load(OLD,'games'))==common
    with patch.object(prior_report,'DEST',dest),patch.object(prior_report,'NAMES',names):
        prior_report.quality(work)
    stats=[]
    for (card,),rows in groups(data,'card'):
        def match(m):
            return {(r['clip'],r['start'],r['n'],r['slot']):int(r['sse']) for r in rows if r['method']==m}
        for m in names[1:]:
            x=match(m)
            for ref in ('base','lower'):
                b=match(ref)
                assert x.keys()==b.keys() and len(b)==640
                delta={k:change(x[k],b[k]) or 0 for k in b}
                i=max(delta,key=delta.get)
                j=min(delta,key=delta.get)
                v=np.array(list(delta.values()))
                stats.append([card,m,ref,change(sum(x.values()),sum(b.values())),int((v<0).sum()),int((v==0).sum()),
                              int((v>0).sum()),int((v<-1).sum()),int((v>1).sum()),int((v>3).sum()),
                              *j,delta[j],*i,delta[i]])
    save(dest,'frames','card method reference sse win tie loss win1 loss1 loss3 best_clip best_start best_n best_slot best worst_clip worst_start worst_n worst_slot worst',stats)

def stress(work):
    result=[]
    original=load(OLD.parent,'control')
    for card in ('1','0'):
        data=load(work,'stress'+card)
        def key(r):return tuple(r[k] for k in ('kind','seed','dx','dy'))
        ref={key(r):r['sse'] for r in original if r['method']=='raw' and r['card']==card}
        assert len(ref)==36 and ref=={key(r):r['sse'] for r in data if r['method']=='base'}
        for k,g in groups(data,'kind dx dy'):
            scores={m:total(q,'sse') for (m,),q in groups(g,'method')}
            result.append([card,*k,*[change(scores[m],scores['base']) for m in ('lower','u8','strata','half4')]])
    save(OUT,'patterns','card kind dx dy lower u8 strata half4',result)

if __name__=='__main__':
    work=Path(sys.argv[1])
    OUT.mkdir(exist_ok=True)
    performance(work,OUT,[*NAMES,'buildonly'])
    if 'speed' not in sys.argv:quality(work,OUT,NAMES)
    if 'patterns' in sys.argv:stress(work)
