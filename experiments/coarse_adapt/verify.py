"""Interleaved timings, per-batch paired quality and the strongest local changes."""
from experiments.coarse_adapt.cases import *
from experiments.pan_luma.real import scores,edge
from experiments.side11.bench import rgba
from experiments.stroke.timing import pairs
from itertools import islice
from contextlib import ExitStack

def timed(out,card,dev):
    stress={}
    for c,i,group,k,s in clips():
        if c=='v10035' and i==114:stress['turn1']=(s[1],s[3])
        if c=='p131371' and i==1210:
            stress['turn2']=(s[0],s[4])
            break
    assert len(stress)==2
    names=list(dev)
    with (out/f'time-{card}.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'case n card method iteration flow compose')
        for tag,(a,b) in [*islice(pairs(TMP),4),*stress.items()]:
            for n in (2,4):
                pred={m:pair(g,a,b,n) for m,g in dev.items()}
                buf=np.empty_like(pred['base'])
                stats={m:[] for m in dev}
                for i in range(-8,24):
                    for j in range(len(names)):
                        m=names[(i+j)%len(names)]
                        x,y=rgba(dev[m],a,b,n,buf)
                        assert min(x,y)>0 and np.array_equal(buf,pred[m])
                        if i>=0:
                            log.writerow([tag,n,card,m,i,x,y])
                            stats[m].append(x+y)
                print(card,tag,n,np.round([np.median(stats[m]) for m in names],4),flush=True)

def draw(out,key,seq,base,v):
    # Local maximum in the direction of the full-batch change.
    m,kind,c,i,n,sign=key
    best=-1
    for j,(r,x,y) in enumerate(zip(seq[1:-1],base,v),1):
        gain=cv.subtract(peak(r,x),peak(r,y),dtype=cv.CV_32F)
        field=cv.boxFilter(gain,-1,(96,64))
        _,hi,_,(px,py)=cv.minMaxLoc(field if sign=='win' else -field)
        if hi<=best:continue
        h,w=r.shape[:2]
        left,top=max(0,min(w-320,px-160)),max(0,min(h-192,py-96))
        crop=np.hstack([im[top:top+192,left:left+320] for im in (r,x,y)])
        best=hi
        slot=j
    if best>=0:
        name='_'.join(map(str,(*key,slot)))
        assert cv.imwrite(str(out/(name+'.png')),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))

def check(out,devices,rest=None):
    dst=out/'images'
    dst.mkdir(exist_ok=rest is not None)
    prior=read(out/'verify.csv') if rest is not None else []
    path=out/('verify.csv' if rest is None else f'rest-{rest}.csv')
    with path.open('x',newline='',buffering=1) as f:
        log=table(f,'clip center group n card method cut cells sse l1 edge temporal bad fix harm')
        for z,(c,i,group,s) in enumerate(cases()):
            if z*8<len(prior):
                chunk=prior[z*8:z*8+8]
                assert len(chunk)==8 and all((r['clip'],r['center'],r['group'],r['n'])==(str(c),str(i),group,str(len(s)-1)) for r in chunk)
                continue
            if z%20==0:print(z,c,i,group,flush=True)
            n=len(s)-1
            masks=[edge(x) for x in s[1:-1]]
            for card,dev in devices.items():
                for m,g in dev.items():
                    u=pair(g,s[0],s[-1],n)
                    side=min(s[0].shape[:2])
                    level=0
                    while level<5 and side>=40:
                        level+=1
                        side=(side+1)//2
                    top=flow_grid(g,s[0].shape,level)
                    cut=int(top[0,0,0]>=16384)
                    if m=='base':
                        ref=u
                        orig=top
                        baseerr=[peak(r,x) for r,x in zip(s[1:-1],ref)]
                        baseline=scores(s,u,masks)+[sum(int((d>32).sum()) for d in baseerr),0,0]
                    cells=int((orig!=top).reshape(-1,2).any(1).sum())
                    if cut or not cells or level<5:
                        assert np.array_equal(ref,u) and cells==0
                        score=baseline
                    else:
                        errs=[peak(r,x) for r,x in zip(s[1:-1],u)]
                        fix=sum(int(((a>32)&(b<=16)).sum()) for a,b in zip(baseerr,errs))
                        harm=sum(int(((b>32)&(a<=16)).sum()) for a,b in zip(baseerr,errs))
                        score=scores(s,u,masks)+[sum(int((d>32).sum()) for d in errs),fix,harm]
                        if card==1 and group in ('motion','fast') and abs(score[0]-baseline[0])>.002*baseline[0]:
                            draw(dst,(m,group,c,i,n,'win' if score[0]<baseline[0] else 'loss'),s,ref,u)
                    log.writerow([c,i,group,n,card,m,cut,cells,*score])

def main(out,names):
    if names[0]=='rest':
        card=int(names[1])
        with methods(out,card,['base',*names[2:]]) as dev:
            check(out,{card:dev},card)
        return
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(out,card,['base',*names])) for card in (1,0)}
        for card in dev:timed(out,card,dev[card])
        check(out,dev)

if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2:])
