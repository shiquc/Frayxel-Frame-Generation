"""Known transparency controls, including a stationary border with no overlay inside."""
import csv
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.side11.bench import rgba, variants


def cases():
    rng = np.random.default_rng(538)
    w,h = 960,540
    for shift in (24,-60):
        bg = cv.resize(rng.integers(12,242,(90,178,3),dtype=np.uint8),
                       (w+abs(shift),h),interpolation=cv.INTER_CUBIC)
        xs = [max(0,-shift)+j*shift//4 for j in range(5)]
        for top,height,vertical in [(105,22,False),(224,31,False),(364,42,False),(116,30,True)]:
            width = 312
            y,x = np.mgrid[:height,:width]
            rim = (y<2)|(y>=height-2)|(x<2)|(x>=width-2)
            rim |= (x%39<2)
            if vertical:
                rim = rim.T
            roi = np.s_[top:top+rim.shape[0],331:331+rim.shape[1]]
            for alpha in (0.0,0.45,0.75):
                seq = []
                for start in xs:
                    im = bg[:,start:start+w].copy()
                    p = im[roi]
                    p[:] = np.rint(p*(1-alpha)+alpha*np.array([16,32,50]))
                    p[rim] = [176,175,158]
                    seq.append(cv.cvtColor(im,cv.COLOR_RGB2RGBA))
                yield shift,top,height,vertical,alpha,seq,roi,rim


def test(root, path, names):
    with variants(root,1,['base',*names],False) as g, path.open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('shift top height vertical alpha method slot zone pixels abs_rgb'.split())
        for dx,y,h,vert,alpha,seq,r,mask in cases():
            for m,gpu in g.items():
                buf = np.empty((3,*seq[0].shape),np.uint8)
                rgba(gpu,seq[0],seq[-1],4,buf)
                for j,b in enumerate(buf,1):
                    diff = cv.absdiff(b[r],seq[j][r])
                    for tag,zone in [('frame',mask),('inside',~mask)]:
                        log.writerow([dx,y,h,int(vert),alpha,m,j,tag,zone.sum(),diff[zone].sum()])


if __name__=='__main__':
    test(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
