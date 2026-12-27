"""Check SDK parity and the position of the thin seam during acceleration."""
import sys,os
from pathlib import Path
from unittest.mock import patch
import numpy as np
from experiments.camera_turn.run import devices,old,review

def main(work,release):
    out=work/'images'
    out.mkdir()
    with devices(work,1,['base','verify']) as dev, patch.dict(os.environ,FRAYXEL_DLL=str(release/'frayxel_gpu.dll')),old.D3D11(1,shader=old.ROOT/'frayxel/midpoint.hlsl') as sdk:
        assert sdk.embedded_shaders
        def render(a,b,n):
            x,y=[old.pair(d,a,b,n) for d in dev.values()]
            assert np.array_equal(x,old.pair(sdk,a,b,n))
            return x[n//2-1],y[n//2-1]
        for i,seq in old.wall([354,356,357,358,441,525,657,659,686,739,825,827]):
            if 356<=i<=358:
                a,b=seq[2:4]
                x,y=render(a,b,2)
                old.compare(out,f'adj-{i}',[a,x,y,b],({356:1340,357:1090,358:890}[i],245,380,228))
            for n in (2,4):
                x,y=render(seq[2-n//2],seq[2+n//2],n)
                review.crops(out,f'{i}-{n}',seq[2],x,y)
                if i==354 and n==4:
                    old.compare(out,'seam354',[seq[2],x,y],(820,190,344,240))
                    with (out/'position.csv').open('x',newline='') as f:
                        w=old.table(f,'frame center darkest_x contrast')
                        for a,label,c in zip([*seq,x,y],[352,353,354,355,356,'base','verify'],[1210,1150,1080,975,844,1050,1050]):
                            v=old.gray(a[200:410,c-70:c+71]).mean(0)
                            w.writerow([label,c,c-70+v.argmin(),round(np.median(v)-v.min(),3)])
                if i in (357,358) and n==2:
                    old.compare(out,f'seam{i}',[seq[2],x,y],({357:1100,358:877}[i],232,550,240))

if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
