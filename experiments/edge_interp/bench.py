"""A/B evaluation on previously registered windows. No game-specific shader inputs."""
from experiments.edge_interp.probe import *
from experiments.history.evaluate import metrics, window, contours
from experiments.motion_regions.check import hd
from experiments.coarse_keep.summary import read
from experiments.grid_shift.report import load

def cases(job):
    if job=='hd':
        for c,i,seq,timed in hd(TMP):
            if len(seq)!=4:
                yield c,i,'hd',[cv.cvtColor(r,cv.COLOR_RGB2RGBA) for r in seq]
        return
    for c,i,group,k,s in clips():
        if job=='screen' and k!=0:continue
        for n in ([2,4] if k in (0,6,16) else [2]):
            yield c,i,group,s[2-n//2:3+n//2]

def test(out,job,card,names,dest):
    dest.mkdir()
    data=load(ROOT/'experiments/grid_shift/results','samples')
    cuts={(r['clip'],int(r['center']),int(r['n'])) for r in data if r['cut0']=='1'}
    with methods(out,card,names) as dev,(dest/'quality.csv').open('x',newline='',buffering=1) as file:
        log=table(file,'clip center group card n method sse l1 edge temporal extra missing bad fix harm diff8 diff32 edge8 changes')
        for c,i,group,s in cases(job):
            a,b=s[0],s[-1]
            n=len(s)-1
            cut=(c,i,n) in cuts
            print(c,i,n,flush=True)
            rgb=[cv.cvtColor(r,cv.COLOR_RGBA2RGB) for r in s]
            targets=window(rgb)
            edges=[contours(r) for r in rgb[1:-1]]
            motion=[edge(r,a,b) for r in s[1:-1]]
            aa,bb=shift(a,1,0),shift(b,1,0)
            for m,g in dev.items():
                u=pair(g,a,b,n)
                flow=flow_grid(g,a.shape,0)
                if m=='base':
                    grid=flow
                    base=u
                    errors=[peak(x,y) for x,y in zip(s[1:-1],base)]
                assert np.array_equal(grid,flow)
                if cut:
                    assert np.array_equal(base,u)
                    continue
                v=pair(g,aa,bb,n)
                images=[cv.cvtColor(z,cv.COLOR_RGBA2RGB) for z in u]
                st=metrics(rgb,targets,edges,images)
                l1=el=bad=fix=harm=d8=d32=e8=changed=0
                for j,(r,x,y,e) in enumerate(zip(s[1:-1],u,v,motion)):
                    z=peak(r,x)
                    l1+=round(cv.norm(r,x,cv.NORM_L1))
                    el+=round(cv.norm(r,x,cv.NORM_L1,e))
                    bad+=count(mask(z,32))
                    fix+=count(mask(errors[j],32),cv.bitwise_not(mask(z,16)))
                    harm+=count(mask(z,32),cv.bitwise_not(mask(errors[j],16)))
                    delta=peak(roi(x),roi(y,1))
                    d8+=count(mask(delta,8))
                    d32+=count(mask(delta,32))
                    e8+=count(roi(e),mask(delta,8))
                    changed+=count(peak(x,base[j]))
                log.writerow([c,i,group,card,n,m,st[0],l1,el,sum(st[3:6]),*st[1:3],bad,fix,harm,d8,d32,e8,changed])

if __name__=='__main__':
    path=Path(sys.argv[1])
    test(path,sys.argv[2],int(sys.argv[3]),['base']+sys.argv[5:],path/sys.argv[4])
