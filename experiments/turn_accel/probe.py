from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import os,sys,ctypes as ct
import cv2 as cv
import numpy as np
from experiments.coarse_keep.run import ROOT,D3D11,pair,gray,table

@contextmanager
def device(work,card,active=True):
    with patch.dict(os.environ,FRAYXEL_DLL=str(work/'build/Release/probe.dll')), D3D11(card,shader=ROOT/'frayxel/midpoint.hlsl') as g:
        assert g.embedded_shaders
        if active:
            g.lib.fxCurve.argtypes=[ct.c_void_p,ct.c_float,ct.c_uint]
            g.lib.fxState.argtypes=[ct.c_void_p,ct.c_void_p]
            g.lib.fxInstallCurve.argtypes=[ct.c_void_p,ct.c_wchar_p]
            if g.lib.fxInstallCurve(g.handle,str(work/'curve.hlsl')):g._fail()
        yield g

def state(g):
    buf=np.zeros(2,np.float32)
    if g.lib.fxState(g.handle,buf.ctypes.data):g._fail()
    return tuple(map(float,buf))

def advance(g,b,n):
    h,w=b.shape[:2]
    out=np.empty((n-1,h,w,4),np.uint8)
    if g.lib.fxInterpolateNext(g.handle,w,h,b.ctypes.data,n,out.ctypes.data,out.nbytes,ct.byref(g.timing)):g._fail()
    return out

def render(g,prev,seq,gain=1,mode=2):
    if g.lib.fxCurve(g.handle,gain,mode):g._fail()
    n=len(seq)-1
    pair(g,prev,seq[0],2)
    return advance(g,seq[-1],n)

def wall(centers):
    cap=cv.VideoCapture(str(ROOT/'runs/showcase_dev5/top10e/v42228.h264'))
    buf=[]
    try:
        for i in range(max(centers)+3):
            ok,pic=cap.read()
            if not ok:raise EOFError(i)
            buf=(buf+[pic])[-9:]
            if i-2 in centers:
                seq=[cv.cvtColor(x,cv.COLOR_BGR2RGBA) for x in buf]
                for n in (2,4):
                    yield i-2,n,seq[6-3*n//2],seq[6-n//2:7+n//2]
    finally:cap.release()

if __name__=='__main__':
    with device(Path(sys.argv[1]),int(sys.argv[2])) as g:
        if g.lib.fxCurve(g.handle,1.,2):g._fail()
        for i,n,prev,seq in wall(range(352,361)):
            pair(g,prev,seq[0],2)
            a=state(g)
            out=advance(g,seq[-1],n)
            print(i,n,a,state(g),flush=True)
