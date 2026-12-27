"""Test for false locks when a periodic pattern lines up after horizontal travel."""
import csv
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.hud.evaluate import scene
from experiments.side11.bench import rgba, variants


def stress(work, dest, names):
    with variants(work,1,['base',*names],False) as g, dest.open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('seed shift n slot method pixels bad'.split())
        for seed in range(2):
            for shift in (24,96,-96):
                for n in (2,4):
                    frames,_ = scene(seed,shift,n)
                    sequence = []
                    for frame in frames:
                        patch = frame[120:180]
                        # Medium grey avoids the existing near-white rule.
                        patch[np.all(patch==[255,40,10],axis=2)] = 205
                        sequence.append(cv.cvtColor(frame,cv.COLOR_RGB2RGBA))
                    for m,gpu in g.items():
                        buf = np.empty((n-1,*sequence[0].shape),np.uint8)
                        rgba(gpu,sequence[0],sequence[-1],n,buf)
                        r = np.s_[124:176,150:1770,:3]
                        mask = np.all(sequence[0][r]==205,axis=2)
                        for j,b in enumerate(buf,1):
                            err = cv.absdiff(b[r],sequence[j][r]).max(2)
                            log.writerow([seed,shift,n,j,m,mask.sum(),(mask & (err>32)).sum()])


if __name__=='__main__':
    stress(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
