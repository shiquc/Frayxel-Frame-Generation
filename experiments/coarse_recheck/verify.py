"""Full replay, one decode for both cards. Check stock, previous and filtered proposals."""
from experiments.coarse_recheck.probe import *

def full(work):
    dst=work/'full'
    dst.mkdir()
    names=['base','guard','both','agree']
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(work,card,names)) for card in (1,0)}
        prior={card:previous(card) for card in dev}
        f=stack.enter_context((dst/'quality.csv').open('x',newline='',buffering=1))
        h=stack.enter_context((dst/'phases.csv').open('x',newline='',buffering=1))
        log=table(f,'clip center group n card method cells sse l1 edge temporal bad fix harm')
        slots=table(h,'clip center group n card method slot sse0 sse')
        seen=set()
        for j,(c,i,group,s) in enumerate(samples()):
            n=len(s)-1
            k=(c,i,group,str(n))
            if j%40==0:print(j,c,i,flush=True)
            assert k not in seen
            seen.add(k)
            a,b=s[0],s[-1]
            level=5 if min(a.shape[:2])>=625 else 4
            for card,gpus in dev.items():
                saved={}
                for m,g in gpus.items():
                    u=pair(g,a,b,n)
                    grid=flow_grid(g,a.shape,level).reshape(-1,2)
                    if m=='base':
                        orig=grid
                        ref=u
                        baseline=[int(prior[card][k,'base'][t]) for t in ['sse','l1','edge','temporal','bad']]+[0,0]
                        assert sum(round(cv.norm(r,x,cv.NORM_L2SQR)) for r,x in zip(s[1:-1],u))==baseline[0]
                    changed=(orig!=grid).any(1)
                    cells=int(changed.sum())
                    if m=='both':assert np.array_equal(grid[changed],saved['guard'][0][changed])
                    if m=='agree':assert np.array_equal(grid[changed],saved['both'][0][changed])
                    parent={'both':'guard','agree':'both'}.get(m)
                    if not cells:
                        assert np.array_equal(ref,u)
                        result=baseline
                    elif parent and np.array_equal(grid,saved[parent][0]):
                        assert np.array_equal(u,saved[parent][1])
                        result=saved[parent][2]
                    else:
                        err0=[peak(r,x) for r,x in zip(s[1:-1],ref)]
                        err=[peak(r,x) for r,x in zip(s[1:-1],u)]
                        fix=sum(int(((x>32)&(y<=16)).sum()) for x,y in zip(err0,err))
                        harm=sum(int(((y>32)&(x<=16)).sum()) for x,y in zip(err0,err))
                        result=scores(s,u,[edge(r) for r in s[1:-1]])+[sum(int((y>32).sum()) for y in err),fix,harm]
                    if m=='guard':
                        assert cells==int(prior[card][k,m]['cells']) and result[0]==int(prior[card][k,m]['sse']),(k,card,m,result)
                    saved[m]=grid,u,result
                    if m!='base' and cells:
                        for slot,(r,x,y) in enumerate(zip(s[1:-1],ref,u),1):
                            slots.writerow([*k,card,m,slot,round(cv.norm(r,x,cv.NORM_L2SQR)),round(cv.norm(r,y,cv.NORM_L2SQR))])
                    if m=='agree' and card==1 and int(prior[card][k,'guard']['cells']) and group not in ('shift','pattern'):
                        # Select identical crops across methods using the change from stock to the original proposal.
                        prev=saved['guard'][1]
                        best=-1
                        for slot,(r,x,y) in enumerate(zip(s[1:-1],ref,prev)):
                            delta=cv.absdiff(peak(r,x),peak(r,y))
                            _,score,_,(cx,cy)=cv.minMaxLoc(cv.boxFilter(delta,cv.CV_32F,(96,64)))
                            if score>best:
                                best=score
                                left=max(0,min(r.shape[1]-256,cx-128))
                                top=max(0,min(r.shape[0]-160,cy-80))
                                pos=slot
                        crop=np.hstack([im[top:top+160,left:left+256] for im in (s[pos+1],ref[pos],prev[pos],u[pos])])
                        assert cv.imwrite(str(dst/f'{c}_{i}_{n}_{pos+1}.png'),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
                    log.writerow([*k,card,m,cells,*result])
        assert len(seen)==815

if __name__=='__main__':full(Path(sys.argv[1]))
