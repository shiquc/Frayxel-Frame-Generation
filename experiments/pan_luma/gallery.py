"""Diagnostic only. Select 192x120 tiles after scoring. All image files stay external."""
from pathlib import Path
from contextlib import ExitStack
import sys
import csv
import cv2
import numpy as np

from experiments.pan_luma.probe import devices,pan,render,flow_grid
from experiments.pan_luma.real import clips
from experiments.pan_luma.follow import windows


def show(seq,key,gpus,engine,out,grids):
    h,w=seq[0].shape[:2]
    truth=np.stack(seq[1:-1])
    images={"truth":truth}
    scores={}
    ref={}
    for m,g in gpus.items():
        pred=render(g,seq)
        images[m]=pred
        diff=pred.astype(np.int32)-truth
        scores[m]=(diff*diff).reshape(-1,h//120,120,w//192,192,4).sum(axis=(2,4,5))
        for level in reversed(range(6)):
            v=flow_grid(g,(h,w),level)
            if m=="ref":ref[level]=v
            dist=np.abs(v-ref[level])
            grids.writerow([key,m,level,v.shape[0]*v.shape[1],int(np.any(dist>0,axis=2).sum()),
                            int(np.any(dist>=32,axis=2).sum())])
    # For the synthetic case use the original loss window, independent of fix.
    delta=scores["two"]-scores["ref"]
    i,y,x=np.unravel_index(delta.argmax(),delta.shape)
    crop=np.s_[i,y*120:y*120+120,x*192:x*192+192]
    name=key+".png"
    panels=np.hstack([im[crop] for im in images.values()])
    if not cv2.imwrite(str(engine/name),cv2.cvtColor(panels,cv2.COLOR_RGBA2BGR)):
        raise OSError(name)
    out.writerow([name,i+1,x*192,y*120,*(s[i,y,x] for s in scores.values()),
                  *(s.sum() for s in scores.values())])


def run(root,work,engine,method="verify"):
    cv2.setNumThreads(2)
    with ExitStack() as stack:
        def table(name,fields):
            f=stack.enter_context((engine/(name+".csv")).open("x",newline=""))
            w=csv.writer(f,lineterminator="\n")
            w.writerow(fields.split())
            return w
        out=table("gallery",f"name slot x y ref two {method} full_ref full_two full_{method}")
        grids=table("grids","case method level cells changed large32")
        for card in (1,0):
            with devices(engine,card,["ref","two",method]) as gpu:
                show(pan(),f"pan-{card}",gpu,engine,out,grids)
                target=("14",516) if card else ("1",28)
                for key,seq in windows(root,work):
                    if tuple(key[:2])==target:
                        show(seq,f"{target[0]}-{target[1]}-{card}",gpu,engine,out,grids)
                        break


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:4]),*sys.argv[4:])
