"""Use the 16 fixed windows from each other showcase game. Score every slot."""
from contextlib import ExitStack
from pathlib import Path
import sys,csv
import cv2 as cv
from experiments.camera_turn.run import devices, old

def other():
    with (old.ROOT/'experiments/showcase080/results/sources.csv').open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        if r['id']=='2':continue
        path=old.ROOT/'runs/showcase_dev5'/('top10'+r['file'])
        v=cv.VideoCapture(str(path))
        print(path.name,flush=True)
        pos=0
        try:
            if path.suffix=='.mp4':
                pos=int(r['first'])
                assert v.set(cv.CAP_PROP_POS_FRAMES,pos) and v.get(cv.CAP_PROP_POS_FRAMES)==pos
            for i in range(16):
                start=int(r['first'])+int(r['step'])*i
                while pos<start:
                    if not v.grab():raise EOFError(path)
                    pos+=1
                seq=[cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA) for j in range(5)]
                pos+=5
                for n in (2,4):
                    yield r['id'],start,n,seq[:n+1]
        finally:
            v.release()

def test(work,mode):
    with ExitStack() as stack:
        gpus={k:stack.enter_context(devices(work,k,['base',mode])) for k in (1,0)}
        for k,g in gpus.items():
            out=work/('final'+str(k))
            out.mkdir()
            for job in ('bench','turns'):
                print(k,job,flush=True)
                old.bench(g,out,job)
            if k==0:
                old.trace(g,out)
                for job in ('wall','game','pan'):
                    old.evaluate(g,out,job)
        f=stack.enter_context((work/('other-'+mode+'.csv')).open('x',newline='',buffering=1))
        log=old.table(f,'card clip start n slot base test l1_base l1_test')
        for c,s,n,seq in other():
            for k,g in gpus.items():
                b,t=[old.pair(v,seq[0],seq[n],n) for v in g.values()]
                for j in range(1,n):
                    log.writerow([k,c,s,n,j,*[round(cv.norm(seq[j],im[j-1],a))
                        for a in (cv.NORM_L2SQR,cv.NORM_L1) for im in (b,t)]])

if __name__=='__main__':test(Path(sys.argv[1]),sys.argv[2])
