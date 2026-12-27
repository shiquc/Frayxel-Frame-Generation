"""Choose crops offline by local error change, never used in the algorithm."""
import os
import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import cv2 as cv
from experiments.coarse_keep.run import ROOT, devices, pair, compare, wall, samples
from frayxel.gpu import D3D11

def crops(out,tag,ref,base,test):
    def error(a):
        return np.sum(cv.absdiff(a,ref).astype(np.float32)**2,axis=2)
    diff=error(base)-error(test)
    score=cv.boxFilter(diff,-1,(320,200),normalize=False,borderType=cv.BORDER_CONSTANT)
    for key,sign in [('better',1),('worse',-1)]:
        region=score[100:-100,160:-160]*sign
        y,x=np.unravel_index(region.argmax(),region.shape)
        name=f'{tag}-{key}'
        print(name,x,y,int(region[y,x]),flush=True)
        compare(out,name,[ref,base,test],(x,y,320,200))

def review(work,release,mode):
    out=work/('crops-'+mode)
    out.mkdir()
    with devices(work,1,['base',mode]) as dev, patch.dict(os.environ,FRAYXEL_DLL=str(release/'frayxel_gpu.dll')),D3D11(1,shader=ROOT/'frayxel/midpoint.hlsl') as sdk:
        assert sdk.embedded_shaders
        def check(seq,n):
            a,b=seq[0],seq[-1]
            base=pair(dev['base'],a,b,n)
            test=pair(dev[mode],a,b,n)
            assert np.array_equal(pair(sdk,a,b,n),base)
            return base,test
        for i,seq in wall([355,356,357,358,359,441,443,444,659,796,812,956]):
            if i in (356,357,358,359):
                base,test=check(seq[2:4],2)
                compare(out,f'adj-{i}',[seq[2],base[0],test[0],seq[3]],({356:1350,357:1100,358:910,359:860}[i],225,360,260))
            n=2 if i in (355,443,444,812) else 4
            j=n//2
            base,test=check(seq[2-j:3+j],n)
            crops(out,str(i),seq[2],base[j-1],test[j-1])
        for _,c,s,n,seq in samples('game'):
            if c not in ('19','20','1') or n!=4:continue
            base,test=check(seq,n)
            j={'1':3,'19':1,'20':2}[c]
            crops(out,'game'+c,seq[j],base[j-1],test[j-1])

if __name__=='__main__':review(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
