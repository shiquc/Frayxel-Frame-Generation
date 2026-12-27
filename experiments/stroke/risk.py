"""Inspect a regression window and a fixed text crop in the same recording."""
from pathlib import Path
import sys
import cv2 as cv
import numpy as np
from experiments.stroke.check import save, variants, rgba, recordings, decode, SOURCES

work,dest = map(Path,sys.argv[1:3])
names = ['base',*sys.argv[3:]]
frames = decode(work.parent/next(path for tag,path,_ in SOURCES if tag=='wwe'),recordings())
with variants(work,1,names,False) as g:
    seq = [frames[2]]
    for m in names:
        out = np.empty((3,*frames[0].shape),np.uint8)
        rgba(g[m],frames[0],frames[4],4,out)
        seq.append(out[1])
    def err(x):
        return cv.absdiff(seq[0],x).max(2)
    for m,x in zip(names[1:],seq[2:]):
        bad = (err(seq[1])<=8)&(err(x)>=32)
        y,z = np.unravel_index(cv.boxFilter(bad.astype('f'),-1,(96,64),normalize=False,borderType=0).argmax(),bad.shape)
        y,z = np.clip(y,32,1048),np.clip(z,48,1872)
        print(m,bad.sum(),z,y,flush=True)
        save(dest,'risk-'+m,[a[y-32:y+32,z-48:z+48] for a in seq],2)
    save(dest,'name',[a[943:968,100:230] for a in seq],2)
