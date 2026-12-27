"""Build diagnostic crops. The empty cells are only used to measure error."""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

from experiments.stroke.check import variants, rgba, save, gray


def regions():
    y, x = np.mgrid[690:720, 518:762]
    # Empty slots shared by all three selected windows. Avoid antialiased edges.
    inner = np.zeros_like(x, bool)
    frame = (y >= 691) & (y <= 694) | (y >= 717)
    for left, right in [(571,575),(597,602),(624,628),(651,655),(677,682),
                        (704,708),(731,735),(757,760)]:
        frame |= (x>=left) & (x<=right)
        if left != 757:
            inner |= (x>=right+3) & (x<left+24) & (y>=698) & (y<=714)
    return {'rim':frame & (x>=571) & (x<=759), 'glass':inner, 'bar':x>=518}


def run(work, dest, card, names):
    dest.mkdir(exist_ok=True, parents=True)
    v = cv2.VideoCapture(str(work.parent/'frayxel-minecraft-081/lumberjack_starter.mp4'))
    masks = regions()
    with variants(work,card,names,False) as g, (dest/f'cells-{card}.csv').open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('start n slot method area count abs_gray bad32'.split())
        for s in (308,368,1681,333):
            v.set(1,s)
            seq = [cv2.cvtColor(v.read()[1],cv2.COLOR_BGR2RGBA) for _ in range(2 if s==333 else 5)]
            crop = np.s_[690:720,518:762]
            for n in ([2] if s==333 else [2,4]):
                out = {}
                for name in names:
                    buf = np.empty((n-1,*seq[0].shape),np.uint8)
                    rgba(g[name],seq[0],seq[-1 if s==333 else n],n,buf)
                    out[name] = buf
                for j in range(1,n):
                    ref = seq[0 if s==333 else j]
                    if s!=333:
                        a,b = gray([seq[0][crop],seq[n][crop]])
                        masks['vary'] = masks['glass'] & (abs(a-b)>=24)
                        for name in names:
                            pred,truth = gray([out[name][j-1][crop],ref[crop]])
                            for area,mask in masks.items():
                                err = abs(pred-truth)[mask]
                                log.writerow([s,n,j,name,area,err.size,err.sum(),(err>=32).sum()])
                    shots = [ref]+[out[name][j-1] for name in names]
                    if s==333:
                        shots.append(seq[1])
                    save(dest,f'cells-{card}-{s}-{n}-{j}',[p[662:720,516:764] for p in shots],1)
    v.release()


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),['base',*sys.argv[4:]])
