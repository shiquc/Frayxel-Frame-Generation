"""Use equally spaced original endpoints for history, score only against hidden frames."""
import csv,sys
from pathlib import Path
from experiments.turn_accel.probe import device,wall,render,state,pair,table,gray,ROOT,cv,np
from experiments.coarse_keep.run import compare
from experiments.camera_turn.run import review

def scores(seq,out):
    j=len(seq)//2
    mid=out[j-1]
    box=np.s_[200:485,425:1625]
    roi=cv.norm(gray(mid[box]),gray(seq[j][box]),cv.NORM_L1)
    sse=round(cv.norm(mid,seq[j],cv.NORM_L2SQR))
    total=temporal=0
    last=None
    for truth,im in zip(seq[1:-1],out):
        d=cv.subtract(im,truth,dtype=cv.CV_16S)
        total+=round(cv.norm(d,cv.NORM_L2SQR))
        temporal+=int(cv.norm(d,cv.NORM_L1) if last is None else cv.norm(d,last,cv.NORM_L1))
        last=d
    return sse,int(roi),total,temporal+int(cv.norm(last,cv.NORM_L1))

def windows():
    with (ROOT/'experiments/wall_turn/results/windows.csv').open() as f:
        picks={i:r['group'] for r in csv.DictReader(f) for i in range(int(r['first_center']),int(r['last_center'])+1)}
    for i,n,prev,seq in wall(picks):
        yield picks[i],i,n,prev,seq

def measure(out,base,g,cases,tag):
    with (out/(tag+'.csv')).open('x',newline='',buffering=1) as f:
        log=table(f,'group frame gap method prev current curve sse area total temporal diff')
        for k,(group,i,n,prev,seq) in enumerate(cases):
            orig=pair(base,seq[0],seq[-1],n)
            old=pair(g,seq[0],seq[-1],n)
            assert state(g)[1]==0
            full=render(g,prev,seq)
            now,curve=state(g)
            past=1000.
            if curve!=0:
                half=render(g,prev,seq,0.5)
                assert state(g)==(now,curve)
            else:half=full
            if curve!=0 or (group=='turn' and i<=360):
                pair(g,prev,seq[0],2)
                past=state(g)[0]
            if k%30==0 or (tag=='wall' and i<=360 and group=='turn'):
                print(tag,k,i,n,past,now,curve,flush=True)
            ref=scores(seq,old)
            for m,v in [('base',orig),('verify',old),('full',full),('half',half)]:
                diff=0 if v is old else int(cv.norm(v.reshape(-1,4),old.reshape(-1,4),cv.NORM_L1))
                log.writerow([group,i,n,m,past,now,curve,*(scores(seq,v) if diff else ref),diff])
            if group=='turn' and i in (353,354,355,356,357,358,441,525,657,659,686,739,825):
                j=n//2
                if i in (354,355,356,357) and n==4:
                    compare(out,f'door-{i}',[seq[j],orig[j-1],old[j-1],full[j-1]],(695,178,446,260))
                if curve and tag=='wall':
                    review.crops(out,f'{i}-{n}',seq[j],old[j-1],full[j-1])

def main(work,card,tag):
    out=work/tag
    out.mkdir()
    with device(work,card,False) as base,device(work,card) as g:
        measure(out,base,g,windows(),'wall')
        from experiments.turn_accel.more import extras,bench
        measure(out,base,g,extras(),'other')
        bench(out,base,g)

if __name__=='__main__':main(Path(sys.argv[1]),int(sys.argv[2]),sys.argv[3])
