"""Second pass with an extra ballot. Reuse already measured baseline scores."""
from experiments.coarse_adapt.verify import *
from experiments.coarse_adapt.report import key

def evaluate(out):
    dst=out/'guard'
    dst.mkdir()
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(out,card,['base','guard'])) for card in (1,0)}
        for card in dev:timed(dst,card,dev[card])
        rows=read(out/'verify.csv')
        for card in dev:
            if (out/f'rest-{card}.csv').exists():rows+=read(out/f'rest-{card}.csv')
        base={(r['card'],*key(r)):r for r in rows if r['method']=='base'}
        assert len(base)==718
        f=stack.enter_context((dst/'guard.csv').open('x',newline='',buffering=1))
        log=table(f,'clip center group n card method cut cells sse l1 edge temporal bad fix harm')
        for z,(c,i,group,s) in enumerate(cases()):
            if z%30==0:print(z,c,i,flush=True)
            n=len(s)-1
            for card,d in dev.items():
                b=base[str(card),str(c),str(i),str(n),group]
                level=5 if min(s[0].shape[:2])>=625 else 4
                ref=pair(d['base'],s[0],s[-1],n)
                top=flow_grid(d['base'],s[0].shape,level)
                v=pair(d['guard'],s[0],s[-1],n)
                new=flow_grid(d['guard'],s[0].shape,level)
                cells=int((top!=new).reshape(-1,2).any(1).sum())
                cut=int(top[0,0,0]>=16384)
                assert cut==int(b['cut'])
                assert sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(s[1:-1],ref))==int(b['sse'])
                if cut or not cells or level<5:
                    assert cells==0 and np.array_equal(v,ref)
                    result=[b[k] for k in 'sse l1 edge temporal bad fix harm'.split()]
                else:
                    x=[peak(r,t) for r,t in zip(s[1:-1],ref)]
                    y=[peak(r,t) for r,t in zip(s[1:-1],v)]
                    fix=sum(int(((a>32)&(e<=16)).sum()) for a,e in zip(x,y))
                    harm=sum(int(((e>32)&(a<=16)).sum()) for a,e in zip(x,y))
                    result=scores(s,v,[edge(t) for t in s[1:-1]])+[sum(int((e>32).sum()) for e in y),fix,harm]
                    if card==1 and group in ('motion','fast') and abs(result[0]-int(b['sse']))>.002*int(b['sse']):
                        draw(out/'images',('guard',group,c,i,n,'win' if result[0]<int(b['sse']) else 'loss'),s,ref,v)
                log.writerow([c,i,group,n,card,'guard',cut,cells,*result])
if __name__=='__main__':evaluate(Path(sys.argv[1]))
