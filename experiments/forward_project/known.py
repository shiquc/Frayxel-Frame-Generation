"""Separate candidate availability from compositing, with precisely moving strips."""
from experiments.forward_project.run import *
from experiments.level_trace.run import synthetic, labels_for, bind, table
import cv2 as cv

def test(out,extra=False):
    names=['base','cross'] if extra else ['base','front','match','both']
    with (out/('known2.csv' if extra else 'known.csv')).open('x',newline='',buffering=1) as f,methods(out,1,names) as dev:
        log=table(f,'clip seed speed inject method endpoints hit sse object outside changed')
        sets={m:bind(g,out) for m,g in dev.items()}
        for c,seed,group,speed,n,a,r,b,pts in synthetic():
            h,w=r.shape[:2]
            goal,idx,_=labels_for(pts,0,(h//4,w//4,4))
            x=(420 if c=='thin' else 180)*2+4*speed
            roi=np.s_[140:580,x:x+(16 if c=='thin' else 240)]
            print(c,seed,speed,flush=True)
            for inject in [0,1]:
                for m,g in dev.items():
                    if inject:sets[m](0,2,goal)
                    else:sets[m]()
                    u=pair(g,a,b,2)[0]
                    grid=flow_grid(g,a.shape,0)
                    if m=='base':base=u; ref=grid
                    assert np.array_equal(grid,ref)
                    hit=(np.linalg.norm(grid.reshape(-1,2)[idx]-goal.reshape(-1,2)[idx],axis=1)<=2).sum()
                    sse=round(cv.norm(u,r,cv.NORM_L2SQR))
                    local=round(cv.norm(u[roi],r[roi],cv.NORM_L2SQR))
                    log.writerow([c,seed,speed,inject,m,len(idx),hit,sse,local,sse-local,
                                  np.count_nonzero((u[roi]!=base[roi]).any(2))])

if __name__=='__main__':test(Path(sys.argv[1]),len(sys.argv)>2)
