"""Byte equality with the unmodified release build. Rigid motion controls."""
from unittest.mock import patch
import os
from experiments.grid_shift.run import *
from frayxel.gpu import D3D11

def verify(out,release):
    with ExitStack() as stack:
        dev={}
        for k in (1,0):
            with patch.dict(os.environ,FRAYXEL_DLL=str(release/'frayxel_gpu.dll')):
                sdk=stack.enter_context(D3D11(k,shader=ROOT/'frayxel/midpoint.hlsl'))
            assert sdk.embedded_shaders
            dev[k]=sdk,stack.enter_context(devices(BUILD,k,['base']))['base']
        log=table(stack.enter_context((out/'verify.csv').open('x',newline='')),'clip center card n dx dy count')
        for c,i,group,k,s in clips():
            if k!=0:continue
            for card,(sdk,g) in dev.items():
                for n in [2,4]:
                    for x,y in [(0,0),(1,0),(4,0),(0,1)]:
                        a,b=[shift(s[j],x,y) for j in (2-n//2,2+n//2)]
                        assert np.array_equal(pair(sdk,a,b,n),pair(g,a,b,n))
                        log.writerow([c,i,card,n,x,y,n-1])
        synth=table(stack.enter_context((out/'rigid.csv').open('x',newline='')),'texture vx vy '+COLS)
        for mode in ['random','repeat']:
            rng=np.random.default_rng(927)
            raw=rng.integers(0,256,(224,400,3),np.uint8)
            if mode=='repeat':raw=np.tile(raw[:13,:9],(18,45,1))[:224,:400]
            scene=cv.cvtColor(cv.resize(raw,(1600,896)),cv.COLOR_BGR2RGBA)
            for vx,vy in [(8,0),(48,0),(24,16),(96,0)]:
                a,ref,b=[np.ascontiguousarray(scene[88+vy*j:808+vy*j,160+vx*j:1440+vx*j]) for j in (-1,0,1)]
                for card,(_,g) in dev.items():
                    base,flag=render(g,a,b,2)
                    sc=Score(ref,a,b,base[0])
                    for x,y in [(1,0),(4,0),(0,1)]:
                        u,ct=render(g,shift(a,x,y),shift(b,x,y),2)
                        synth.writerow([mode,vx,vy,'synthetic',0,'rigid',0,2,1,card,x,y,flag,ct,*sc.measure(u[0],x,y)])

if __name__=='__main__':
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
