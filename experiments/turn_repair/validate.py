"""Replay selected examples with an independent DLL, then time and verify the two cards."""
from pathlib import Path
from unittest.mock import patch
import sys,os
import numpy as np
from experiments.turn_repair.run import devices,old
from experiments.camera_turn.other import other
from experiments.coarse_keep import review
from experiments.turn_accel.evaluate import scores
from experiments.turn_accel.probe import advance
from experiments.coarse_keep.summary import read
from contextlib import ExitStack

def images(work,release,dev,method):
    out=work/('images-'+method)
    out.mkdir()
    with patch.dict(os.environ,FRAYXEL_DLL=str(release/'frayxel_gpu.dll')),old.D3D11(1,shader=old.ROOT/'frayxel/midpoint.hlsl') as sdk:
        assert sdk.embedded_shaders
        def render(a,b,n):
            base,test=[old.pair(d,a,b,n) for d in dev.values()]
            assert np.array_equal(base,old.pair(sdk,a,b,n))
            return base[n//2-1],test[n//2-1]
        for i,seq in old.wall([354,355,356,357,358,359,441,524,525,657,659,686,739,796,813,825,956]):
            if 356<=i<=358:
                a,b=seq[2:4]
                x,y=render(a,b,2)
                old.compare(out,f'adj-{i}',[a,x,y,b],({356:1340,357:1090,358:890}[i],245,380,228))
            for n in (2,4):
                x,y=render(seq[2-n//2],seq[2+n//2],n)
                review.crops(out,f'{i}-{n}',seq[2],x,y)
                if i==354 and n==4:old.compare(out,'door354',[seq[2],x,y],(695,178,446,260))
                if i in (357,358,359) and n==2:
                    old.compare(out,f'seam{i}',[seq[2],x,y],({357:1100,358:877,359:740}[i],232,550,240))

def sequence(work,dev,method):
    used={i for r in read(old.ROOT/'experiments/wall_turn/results/windows.csv')
          for i in range(int(r['first_center'])-6,int(r['last_center'])+3)}
    with (work/('stream-'+method+'.csv')).open('x',newline='',buffering=1) as f:
        write=old.table(f,'group frame method sse area total temporal diff')
        for i,seq in old.wall(range(2,1144,4)):
            if i==2:
                for g in dev.values():old.pair(g,seq[0],seq[-1],4)
                continue
            group='overlap' if used.intersection(range(i-6,i+3)) else 'fresh'
            x,y=[advance(g,seq[-1],4) for g in dev.values()]
            diff=int(old.cv.norm(y.reshape(-1,4),x.reshape(-1,4),old.cv.NORM_L1))
            a=scores(seq,x)
            b=scores(seq,y) if diff else a
            write.writerow([group,i,'base',*a,0])
            write.writerow([group,i,method,*b,diff])
            if i%200==2:print('stream',i,flush=True)

def run(work,release,method,screen):
    with ExitStack() as stack:
        gpus={}
        for k in (1,0):
            dev=stack.enter_context(devices(work,k,['base',method]))
            gpus[k]=dev
            out=work/(screen if k==1 else 'amd-'+method)
            if k==0:out.mkdir()
            for job in ('bench','turns'):
                print('timing',k,job,flush=True)
                old.bench(dev,out,job)
            if k==1:images(work,release,dev,method)
            else:
                old.trace(dev,out)
                for job in ('wall','game','pan'):old.evaluate(dev,out,job)
        f=stack.enter_context((work/('other-'+method+'.csv')).open('x',newline='',buffering=1))
        log=old.table(f,'card clip start n slot base test l1_base l1_test')
        for c,s,n,seq in other():
            for k,g in gpus.items():
                b,t=[old.pair(v,seq[0],seq[n],n) for v in g.values()]
                for j in range(1,n):
                    log.writerow([k,c,s,n,j,*[round(old.cv.norm(seq[j],im[j-1],a))
                        for a in (old.cv.NORM_L2SQR,old.cv.NORM_L1) for im in (b,t)]])
        sequence(work,gpus[1],method)

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
