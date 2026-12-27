"""Inspect local regressions around independently scored 2x and 4x outputs."""
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.stroke.check import windows, variants, rgba, save


def inspect(work, dest):
    with variants(work,1,['base','still','wide'],False) as g:
        for tag,s,n,a,_ in windows(work.parent,'other'):
            if (tag,s,n)!=('hunter',256,2):
                continue
            panels = [a[1]]
            for gpu in g.values():
                im = np.empty((1,*a[0].shape),np.uint8)
                rgba(gpu,a[0],a[-1],n,im)
                panels.append(im[0])
            def errors(im):
                return cv.absdiff(im,a[1]).max(axis=2)
            bad = (errors(panels[1])<=8) & (errors(panels[-1])>=32)
            heat = cv.boxFilter(bad.astype('f'),-1,(122,48),normalize=False,borderType=0)
            y,x = np.unravel_index(heat.argmax(),heat.shape)
            y,x = np.clip(y,24,1056),np.clip(x,61,1859)
            print('new errors, crop center',bad.sum(),x,y)
            save(dest,'hunter-257',[b[y-24:y+24,x-61:x+61] for b in panels],2)
            break


if __name__=='__main__':
    inspect(Path(sys.argv[1]),Path(sys.argv[2]))
