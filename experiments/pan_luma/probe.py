"""Reproduce the portable pan and measure where flow grids diverge."""
import ctypes as ct
from contextlib import contextmanager, ExitStack
import csv
import hashlib
import os
from functools import lru_cache
from pathlib import Path
import sys
from unittest.mock import patch

import cv2
import numpy as np

from experiments.pan_luma.build import ROOT, HERE
from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import rgba
from frayxel.gpu import D3D11


@lru_cache(maxsize=1)
def texture():
    v,u = np.ogrid[256:1344,224:2720]
    z = ((u//15)*15731 ^ (v//13)*789221)*1376312589
    k = ((z>>7)&31)+((u//83+v//71)%2)*24+((u+v)//3%55)
    tex = np.full((1088,2496,4),255,np.uint8)
    for i,c in enumerate((32,72,109)):
        tex[:,:,i] = k+c
    y,x = np.ogrid[:1080,:1920]
    fixed = ((abs(x-960)<2)&(abs(y-540)<19) | (abs(y-540)<2)&(abs(x-960)<19)
             | (y>990)&(y<1007)&(x>108)&(x<410)&(x%18<14))
    return tex,np.where(fixed)


def pan(dx=23,dy=2,n=4):
    tex,fixed = texture()
    if abs(dx*n)>288 or not 0<=dy*n<=8: raise ValueError("Outside texture")
    seq = []
    for t in range(n+1):
        u,v = 288+dx*t,dy*t
        a = tex[v:v+1080,u:u+1920].copy()
        a[fixed] = 255
        seq.append(a)
    return seq


@contextmanager
def devices(work,card,methods):
    with ExitStack() as stack:
        gpus = {}
        for m in methods:
            dll = "base" if m=="base" else "probe"
            with patch.dict(os.environ, FRAYXEL_DLL=str(work/(dll+".dll"))):
                g = stack.enter_context(D3D11(card,shader=work/(dll+".hlsl")))
            assert g.embedded_shaders
            if m not in ("base","ref","ref_local","cost16","break16","trace16","traceA"):
                if g.lib.fxSetLumaMode(g.handle, 2): raise RuntimeError(g.lib.fxLastError())
            if m.endswith("_local"):
                if g.lib.fxSetWideMotion(g.handle,0): raise RuntimeError(g.lib.fxLastError())
            if m not in ("base","ref","two","ref_local","two_local"):
                from experiments.pan_luma.kernels import shader
                code, passes = shader(m)
                path = work/(m+".hlsl")
                path.write_text(code,encoding="utf8")
                call = g.lib.fxTestPass
                call.argtypes = [ct.c_void_p,ct.c_wchar_p,ct.c_int]
                for slot in passes:
                    if call(g.handle,str(path),slot): raise RuntimeError(g.lib.fxLastError())
            gpus[m] = g
        yield gpus


def render(g,seq):
    n = len(seq)-1
    out = np.empty((n-1,*seq[0].shape),np.uint8)
    rgba(g,seq[0],seq[-1],n,out)
    return out


def diagnose(work,card,methods,name):
    seq = pan()
    with devices(work,card,methods) as gpus, (work/f"{name}-{card}.csv").open("x",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow("method level sse l1 sha256 cells changed forward backward epe".split())
        grids = {}
        for m,g in gpus.items():
            out = render(g,seq)
            sse = sum(int(cv2.norm(im,t,cv2.NORM_L2SQR)) for im,t in zip(out,seq[1:-1]))
            l1 = sum(int(cv2.norm(im,t,cv2.NORM_L1)) for im,t in zip(out,seq[1:-1]))
            digest = hashlib.sha256(out).hexdigest()
            for l in reversed(range(6)):
                v = flow_grid(g,out.shape[1:],l)
                if m=="ref": grids[l] = v
                np.save(work/f"{name}-{card}-{m}-{l}.npy",v)
                diff = np.count_nonzero(np.any(v!=grids[l],axis=-1))
                err = np.linalg.norm((v-[-92,-8,92,8]).reshape(-1,2,2),axis=2)
                val = (err<max(2,1<<l)).sum(axis=0)
                writer.writerow([m,l,sse,l1,digest,len(err),diff,*val,err.mean()])
                print(m,l,sse,diff,*val,round(err.mean(),2))


if __name__ == "__main__":
    cv2.setNumThreads(2)
    for c in (1,0):
        diagnose(Path(sys.argv[1]).resolve(),c,sys.argv[3:] or ["ref","two","ref_local","two_local"],sys.argv[2])
