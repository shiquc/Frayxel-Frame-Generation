"""Run an unbroken 4x sequence. Report windows disjoint from all original picks separately."""
import csv,sys
from pathlib import Path
from experiments.turn_accel.probe import ROOT,cv,np,device,pair,advance,state,table
from experiments.turn_accel.evaluate import scores
from experiments.coarse_keep.run import compare

def stream(work):
    with (ROOT/'experiments/wall_turn/results/windows.csv').open() as f:
        used={i for r in csv.DictReader(f) for i in range(int(r['first_center'])-6,int(r['last_center'])+3)}
    cap=cv.VideoCapture(str(ROOT/'runs/showcase_dev5/top10e/v42228.h264'))
    with device(work,1) as g, device(work,1) as ref, (work/'stream.csv').open('x',newline='',buffering=1) as f:
        if g.lib.fxCurve(g.handle,1.,2) or ref.lib.fxCurve(ref.handle,0.,2):raise RuntimeError()
        log=table(f,'group frame gap method prev current curve sse area total temporal diff')
        buf=[]
        for i in range(1146):
            ok,img=cap.read()
            if not ok:raise EOFError(i)
            buf.append(cv.cvtColor(img,cv.COLOR_BGR2RGBA))
            if i==4:
                for d in (ref,g):pair(d,buf[0],buf[-1],4)
                last=state(g)[0]
            elif i>=8 and i%4==0:
                old=advance(ref,buf[-1],4)
                full=advance(g,buf[-1],4)
                cur,curve=state(g)
                assert state(ref)==(cur,curve)
                group='overlap' if used.intersection(range(i-8,i+1)) else 'fresh'
                a=scores(buf,old)
                diff=int(cv.norm(full.reshape(-1,4),old.reshape(-1,4),cv.NORM_L1))
                b=scores(buf,full) if diff else a
                for m,v,delta in [('verify',a,0),('full',b,diff)]:
                    log.writerow([group,i-2,4,m,last,cur,curve,*v,delta])
                if i%200==0:print(i,flush=True)
                last=cur
            if i and i%4==0:buf=buf[-1:]
    cap.release()

if __name__=='__main__':stream(Path(sys.argv[1]))
