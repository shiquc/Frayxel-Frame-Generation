"""Summarize the fixed list, counting each batch only once per device and method."""
from experiments.texture_pyramid.probe import *
from collections import defaultdict
METRICS='sse l1 edge temporal bad'.split()
DEST=HERE/'results'

def quality(work,partial=False):
    data=load(work,'games')
    raw=defaultdict(dict)
    for r in data:
        key=tuple(r[h] for h in ('card','clip','start','n','slot'))
        assert r['method'] not in raw[key]
        raw[key][r['method']]=np.array([int(r[h]) for h in METRICS],np.int64)
    batches=defaultdict(dict)
    for key,rows in raw.items():
        if len(rows)==len(NAMES):batches[key[:-1]][key[-1]]=rows
    stats=defaultdict(list)
    phases=defaultdict(list)
    deltas=[]
    examples=[]
    for b,slots in batches.items():
        card,c,start,n=b
        if len(slots)!=int(n)-1:
            assert partial
            continue
        assert set(slots)==set(map(str,range(1,int(n))))
        a=sum(row['base'] for row in slots.values())
        for m in NAMES[1:]:
            values=sum(row[m] for row in slots.values())
            deltas.append([*b,m,*[change(int(x),int(y)) for x,y in zip(values,a)]])
            for tag,i in [('all','all'),('all',n),(c,'all')]:
                stats[card,tag,i,m].append((a,values))
            for i,row in slots.items():
                t,x=row['base'][0],row[m][0]
                phases[card,n,i,m].append((t,x))
                examples.append([*b,i,m,int(x-t),change(int(x),int(t))])
    summaries=[]
    for k,pairs in sorted(stats.items()):
        a,v=np.array(pairs).transpose(1,0,2)
        diff=v[:,0]-a[:,0]
        pct=100*diff/np.maximum(a[:,0],1)
        omit=int(diff.argmin())
        row=[*k,len(diff),int((diff<0).sum()),int((diff==0).sum()),int((diff>0).sum()),
             *[change(int(i),int(j)) for i,j in zip(v.sum(0),a.sum(0))],
             *np.round([pct.min(),np.median(pct),pct.max()],6),
             change(int(v[:,0].sum()-v[omit,0]),int(a[:,0].sum()-a[omit,0])),
             int((pct < -1).sum()),int((pct>1).sum())]
        summaries.append(row)
        if k[1:3]==('all','all'):print(*row)
    if partial:return
    assert len(raw)==1280 and len(batches)==640 and len(data)==5120
    assert len(deltas)==1920
    save(DEST,'batches','card clip start n method sse l1 edge temporal bad',deltas)
    save(DEST,'summary','card clip n method batches win tie loss sse l1 edge temporal bad best median worst without_best win1 loss1',summaries)
    phase=[]
    for k,rows in sorted(phases.items()):
        a,x=np.array(rows).T
        assert len(a)==160
        phase.append([*k,change(int(x.sum()),int(a.sum())),int((x<a).sum()),int((x>a).sum())])
    save(DEST,'phases','card n slot method sse win loss',phase)
    top=[]
    for m in NAMES[1:]:
        for c in map(str,range(10)):
            q=[r for r in examples if r[0]=='1' and r[5]==m and r[1]==c]
            for suffix,fn in [('win',min),('loss',max)]:
                row=fn(q,key=lambda r:r[6])
                if row[6]==0 or (row[6]<0)!=(suffix=='win'):continue
                _,_,s,n,j,*_=row
                name,=(work/'examples').glob(f'{c}_{m}_{suffix}_{s}_{n}_{j}_*.png')
                top.append([*row,name.name])
    save(DEST,'examples','card clip start n slot method delta_sse sse_pct file',top)

def timing(work):
    raw=load(work,'timing')
    assert len(raw)==1792
    detail=[]
    summary=[]
    for k,g in groups(raw,'card n'):
        ref={}
        for (c,m),d in groups(g,'clip method'):
            assert len(d)==28
            times=np.array([[float(r['flow']),float(r['compose'])] for r in d])
            median,tail=np.percentile(times.sum(1),[50,95])
            ref[c,m]=[median,tail,np.median(times[:,0])]
        for m in NAMES:
            v=[]
            for c in sorted({r['clip'] for r in g}):
                x,y,z=ref[c,m]
                b=ref[c,'base'][0]
                row=[x,y,z,x-b,100*(x/b-1)]
                detail.append([*k,c,m,*np.round(row,6)])
                v.append(row)
            row=[*k,m,*np.round(np.median(v,axis=0),6)]
            summary.append(row)
            print(*row)
    cols='method median_ms p95_ms flow_ms delta_ms delta_pct'
    save(DEST,'speed','card n '+cols,summary)
    save(DEST,'timing','card n clip '+cols,detail)

def control(work):
    rows=load(work,'control')
    assert len(rows)==144
    results=[]
    for k,g in groups(rows,'card kind'):
        a,x=([r for r in g if r['method']==m] for m in ('raw','full'))
        assert len(a)==len(x)==18
        d=[int(r['sse'])-int(b['sse']) for b,r in zip(a,x)]
        results.append([*k,sum(v<0 for v in d),sum(v==0 for v in d),sum(v>0 for v in d),
                        change(total(x,'sse'),total(a,'sse')),
                        *[round(np.mean([float(r[key]) for r in q]),5) for key in ['wrong0','wrong2'] for q in [a,x]],total(g,'cut')])
    save(DEST,'control','card kind win tie loss sse original_error0 full_error0 original_error2 full_error2 cuts',results)
    detail=load(work/'trace','trace')
    assert len(detail)==72
    trace=[]
    for k,g in groups(detail,'card kind'):
        assert len(g)==18
        trace.append([*k,min(float(r['min_half']) for r in g),max(float(r['max_half']) for r in g),
                      min(int(r['different_half']) for r in g),max(int(r['different_half']) for r in g),
                      *[round(np.mean([float(r[n]) for r in g]),5) for n in ['zero2','zero1','zero0']]])
    save(DEST,'trace','card kind min_half max_half min_different max_different zero2 zero1 zero0',trace)

if __name__=='__main__':
    DEST.mkdir(exist_ok=True)
    work=Path(sys.argv[1])
    quality(work)
    control(work)
    timing(work)
