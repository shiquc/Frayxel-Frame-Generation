"""Measure the same vertical seam on held-out real midpoints and generated images."""
from pathlib import Path
import sys
import numpy as np
import cv2 as cv
from experiments.coarse_keep.archive import save

def measure(work,out):
    rows=[]
    for i,left in [(357,1100),(358,877),(359,740)]:
        panels=np.hsplit(cv.imread(str(work/'images-flat'/f'seam{i}.png'),cv.IMREAD_GRAYSCALE),3)
        for label,im in zip(('truth','base','flat'),panels):
            crop=im[270-232:460-232].astype(np.float32)
            cols=crop.mean(0)
            x=cols.argmin()
            contrast=np.median(cols)-cols[x]
            rows.append([i,label,int(x+left),round(float(contrast),2)])
    save(out,'position','frame method darkest_x contrast',rows)

if __name__=='__main__':measure(Path(sys.argv[1]),Path(sys.argv[2]))
