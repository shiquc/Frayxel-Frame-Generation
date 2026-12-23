"""Test alternative rounding against grids and losses, with no GPU name checks."""
from pathlib import Path
import sys
import csv
import cv2
import numpy as np
from experiments.pan_luma.probe import devices,pan,render,flow_grid
from experiments.pan_luma.real import clips


def cases(root,work):
    for x,y in ((23,2),(-64,2),(-26,2),(18,2),(12,2),(19,0)):
        yield "pattern",x,y,pan(x,y)
    for clip,s,seq in clips(root,work,{("17",64),("19",240),("14",480),("16",272),("18",152)}):
        yield clip,s,0,seq


def run(root,work,engine):
    cv2.setNumThreads(2)
    with (engine/"rounding.csv").open("x",newline="",buffering=1) as f:
        wr=csv.writer(f,lineterminator="\n")
        wr.writerow("card clip start dy method sse level5 level4 level3 level2".split())
        for card in (1,0):
            with devices(engine,card,["ref","fused","nearest","trunc","float"]) as gp:
                for clip,x,y,seq in cases(root,work):
                    for m,g in gp.items():
                        out=render(g,seq)
                        short=min(seq[0].shape[:2])
                        levels=[l for l in (5,4,3,2) if (short+(1<<(l-1))-1)//(1<<(l-1))>=40]
                        grids=[flow_grid(g,seq[0].shape,l) for l in levels]
                        if m=="ref": ref=grids
                        delta=[np.count_nonzero(np.any(a!=b,axis=2)) for a,b in zip(grids,ref)]
                        sse=sum(round(cv2.norm(im,t,cv2.NORM_L2SQR)) for im,t in zip(out,seq[1:-1]))
                        wr.writerow([card,clip,x,y,m,sse,*([""]*(4-len(delta))),*delta])


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
