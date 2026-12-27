"""Repeat with just one reference and one variant owning full-size GPU images."""
from experiments.texture_pack.probe import *
from experiments.texture_pack.report import OUT
import time
from experiments.texture_pyramid.control import cases

def controls(work,card,dev):
    rows=[]
    with (work/f'stress{card}.csv').open('x',newline='') as f:
        log=table(f,'kind seed dx dy method sse')
        for kind,seed,dx,dy,s in cases():
            for m,g in dev.items():
                u=pair(g,s[0],s[-1],4)
                roi=np.s_[144:-144,144:-144,:]
                score=sum(round(cv.norm(x[roi],y[roi],cv.NORM_L2SQR)) for x,y in zip(s[1:-1],u))
                log.writerow([kind,seed,dx,dy,m,score])
    for (kind,),g in groups(load(work,f'stress{card}'),'kind'):
        a=[int(r['sse']) for r in g if r['method']=='base']
        for m in dev:
            if m=='base':continue
            b=[int(r['sse']) for r in g if r['method']==m]
            assert len(a)==len(b)==18
            d=np.array(b)-a
            rows.append([card,kind,m,change(sum(b),sum(a)),int((d<0).sum()),int((d==0).sum()),int((d>0).sum())])
    save(OUT,f'stress{card}','card kind method sse win tie loss',rows)

def repeat(work,card,names):
    path=work/f'repeat{card}.csv'
    with devices(work,card,['base',*names]) as dev:
        # Wait for the quality run to release the full-size allocations.
        for i in range(200):
            if len(load(work/'four','games'))==5120 and (card==0 or (work/'done0.txt').exists()):break
            time.sleep(3)
        else:raise RuntimeError('quality pending')
        time.sleep(5)
        with path.open('x',newline='',buffering=1) as f:
            log=table(f,'card method clip n round kind flow compose')
            data=list(islice(pairs(TMP),4))
            for k,name in enumerate(names):
                g=dev[name]
                for clip,(a,b) in data[::-1]:
                    for n in (4,2):
                        ref={m:pair(dev[m],a,b,n) for m in ('base',name)}
                        out=np.empty_like(ref[name])
                        for j in range(-8,24):
                            order=('base',name)
                            if (j+k)%2:order=order[::-1]
                            for m in order:
                                x,y=rgba(dev[m],a,b,n,out)
                                assert min(x,y)>0 and np.array_equal(ref[m],out)
                                if j>=0:log.writerow([card,name,clip,n,j,m,x,y])
                # Release the previous full-size texture set before the next variant.
                sample=a[:64,:64].copy()
                pair(g,sample,sample,2)
                print(card,name,'done',flush=True)
        controls(work,card,dev)
    if card==0:(work/'done0.txt').write_text('ok')

def summarize(work,card):
    data=load(work,f'repeat{card}')
    detail=[]
    index=[]
    for (m,n),g in groups(data,'method n'):
        values=[]
        for (clip,),rows in groups(g,'clip'):
            stats={}
            for (v,),s in groups(rows,'kind'):
                assert len(s)==24
                a=np.array([[float(r['flow']),float(r['compose'])] for r in s])
                stats[v]=[np.median(a.sum(1)),np.percentile(a.sum(1),95),*np.median(a,axis=0)]
            b,_,f,y=stats['base']
            q,p,t,z=stats[m]
            v=[b,q,p,q-b,100*(q/b-1),t-f,z-y]
            values.append(v)
            detail.append([card,m,n,clip,*np.round(v,6)])
        assert len(values)==4
        r=[card,m,n,*np.round(np.median(values,axis=0),6)]
        index.append(r)
        print(*r)
    cols='base_ms ms p95_ms delta_ms delta_pct flow_delta compose_delta'
    save(OUT,f'repeat_cases{card}','card method n clip '+cols,detail)
    save(OUT,f'repeat{card}','card method n '+cols,index)

if __name__=='__main__':
    work=Path(sys.argv[1])
    card=int(sys.argv[2])
    if len(sys.argv)>3:repeat(work,card,sys.argv[3:])
    summarize(work,card)
