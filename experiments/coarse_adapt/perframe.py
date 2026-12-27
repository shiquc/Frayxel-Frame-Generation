"""Recheck every changed game batch by phase and save its most affected crop."""
from experiments.coarse_adapt.blind import *
from experiments.coarse_adapt.report import change

def phases(work):
    out=work/'blind'
    rows=load(out,'quality')
    assert len(rows)==1440
    selected={(r['clip'],int(r['center']),int(r['n'])) for r in rows if int(r['cells'])}
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(work,card,NAMES)) for card in (1,0)}
        f=stack.enter_context((out/'phases.csv').open('x',newline='',buffering=1))
        log=table(f,'clip center kind tag n card slot sse0 sse pct changed bad0 bad')
        for c,i,kind,tag,buf in frames(out):
            for n in [2,4]:
                if (c,i,n) not in selected:continue
                seq=buf[2-n//2:3+n//2]
                for card,devices in dev.items():
                    truth={r['method']:int(r['sse']) for r in rows if (r['clip'],int(r['center']),int(r['n']),int(r['card']))==(c,i,n,card)}
                    a,b=[pair(g,seq[0],seq[-1],n) for g in devices.values()]
                    for method,pred in zip(NAMES,[a,b]):
                        assert sum(round(cv.norm(r,x,cv.NORM_L2SQR)) for r,x in zip(seq[1:-1],pred))==truth[method]
                    for j,(r,x,y) in enumerate(zip(seq[1:-1],a,b),1):
                        u,v=[round(cv.norm(r,q,cv.NORM_L2SQR)) for q in (x,y)]
                        log.writerow([c,i,kind,tag,n,card,j,u,v,change(v,u),cv.countNonZero(peak(x,y)),
                                      int((peak(r,x)>32).sum()),int((peak(r,y)>32).sum())])
                        if card==1 and v>u*1.005:
                            draw(out/'images',('slot'+str(j),kind,c,i,n,'loss'),[None,r,None],[x],[y])
                        if c=='s207921' and i==68 and card==1:
                            for slot,img in enumerate(seq):
                                cv.imwrite(str(out/f'input-{n}-{slot}.png'),cv.resize(cv.cvtColor(img,cv.COLOR_RGBA2BGR),(480,270)))
if __name__=='__main__':phases(Path(sys.argv[1]))
