"""Compare the hook-disabled probe to the shipped v0.9.1 D3D11 library."""
import hashlib
import os
import sys
from zipfile import ZipFile
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import Probe, D3D11, cases, out, root, scene


def check(card):
    with ZipFile(root/'packages/windows/Frayxel-SDK-0.9.1-D3D11-win64.zip') as sdk:
        binary=sdk.read('bin/x64/frayxel_gpu.dll')
    path=out/'official.dll'
    path.write_bytes(binary)
    print('Official',hashlib.sha256(binary).hexdigest())
    with Probe(card) as p:
        os.environ['FRAYXEL_DLL']=str(path)
        with D3D11(card) as ref:
            assert ref.adapter==p.adapter and ref.embedded_shaders
            count=0
            for suite in ('real','six','transfer','lines'):
                for idx,(name,x,_) in enumerate(cases(suite)):
                    if idx%9:
                        continue
                    n=len(x)-1
                    p.mode(x[0].shape,7)
                    p.interpolate_batch(x[0],x[-1],n)
                    p.mode(x[0].shape,0)
                    expected=ref.interpolate_batch(x[0],x[-1],n)
                    actual=p.interpolate_batch(x[0],x[-1],n)
                    if not np.array_equal(expected,actual):
                        raise ValueError((suite,name,n,np.count_nonzero(actual!=expected)))
                    count+=len(expected)
            print('Identical output frames',count)
            seq,_=scene('tilted',8,7.5,0,123)
            for mode in (2,7,8):
                for a,b,sign in [(0,2,1),(2,0,-1)]:
                    p.mode(seq[0].shape,mode)
                    p.interpolate_batch(seq[a],seq[b],2)
                    diag=p.diag()
                    if not (diag[5]>.5 and abs(diag[4]-sign*7.5)<.2):
                        raise ValueError((diag,sign,mode))
            print('Forward and reverse profile shifts OK')


if __name__=='__main__':
    check(int(sys.argv[1]))
