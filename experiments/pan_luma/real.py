"""Paired scores against real intermediate frames. A fresh history for each window."""
from contextlib import ExitStack
import csv
from pathlib import Path
import sys
import cv2
import numpy as np
from experiments.pan_luma.select import inputs, normal
from experiments.pan_luma.probe import devices, render
from experiments.pan_luma.build import HERE, ROOT


def load(path):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def clips(root,work,subset=None):
    rows = load(work/"windows.csv")
    for path,row in inputs(root):
        clip = row["id"]
        starts = [int(r["start"]) for r in rows if r["clip"]==clip]
        if subset is not None:
            starts = [i for i in starts if (clip,i) in subset]
        if not starts: continue
        cap = cv2.VideoCapture(str(path))
        pos = 0
        try:
            for s in starts:
                while pos<s:
                    if not cap.grab(): raise EOFError(path)
                    pos+=1
                seq = [normal(cap.read()[1],not row["scan4_start_last_stride"]) for _ in range(5)]
                pos+=5
                yield clip,s,[cv2.cvtColor(x,cv2.COLOR_RGB2RGBA) for x in seq]
        finally:
            cap.release()


def edge(im):
    g = cv2.cvtColor(im,cv2.COLOR_RGBA2GRAY)
    return cv2.compare(cv2.morphologyEx(g,cv2.MORPH_GRADIENT,np.ones((3,3),np.uint8)),32,cv2.CMP_GE)


def scores(seq,out,bands):
    err = l1 = detail = temporal = 0
    prev = None
    for t,p,mask in zip(seq[1:-1],out,bands):
        err+=round(cv2.norm(t,p,cv2.NORM_L2SQR))
        l1+=int(cv2.norm(t,p,cv2.NORM_L1))
        detail+=int(cv2.norm(t,p,cv2.NORM_L1,mask))
        diff=cv2.subtract(p,t,dtype=cv2.CV_16S)
        temporal+=int(cv2.norm(diff,cv2.NORM_L1) if prev is None else cv2.norm(diff,prev,cv2.NORM_L1))
        prev=diff
    return [err,l1,detail,temporal+int(cv2.norm(prev,cv2.NORM_L1))]


def run(root,work,card,methods,tag):
    cv2.setNumThreads(2)
    with devices(work,card,methods) as gpus, (work/f"{tag}-{card}.csv").open("x",newline="",buffering=1) as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow("clip start n card method width height sse l1 edge temporal versus_two".split())
        for i,(clip,s,allframes) in enumerate(clips(root,work)):
            if i%20==0: print(i,card,clip,s,flush=True)
            for n in (4,2):
                seq = allframes[:n+1]
                masks = [edge(t) for t in seq[1:-1]]
                for m,g in gpus.items():
                    pred=render(g,seq)
                    if m=="two":
                        two = pred
                        same = scores(seq,pred,masks)
                    dist=int(cv2.norm(two.reshape(-1,4),pred.reshape(-1,4),cv2.NORM_L1)) if m!="two" else 0
                    values=scores(seq,pred,masks) if dist else same
                    w.writerow([clip,s,n,card,m,seq[0].shape[1],seq[0].shape[0],*values,dist])


if __name__ == "__main__":
    methods = ["two","base","guard","pair","noinner"] if len(sys.argv)==5 else ["two",*sys.argv[5:]]
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),int(sys.argv[3]),methods,sys.argv[4])
