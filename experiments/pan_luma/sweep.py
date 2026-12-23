"""Stress motion ambiguity, separately from the actual recorded transitions."""
from pathlib import Path
import sys
import csv
import cv2
import numpy as np
from experiments.pan_luma.probe import devices, pan, render
from experiments.pan_luma.real import clips,load,edge,scores


def translated(im,dx,dy):
    # A known camera move over one real frame. Keep these out of the real scores.
    h,w=im.shape[:2]
    canvas=cv2.resize(im,(w+abs(dx)*4,h+abs(dy)*4),interpolation=cv2.INTER_CUBIC)
    return [np.ascontiguousarray(canvas[y:y+h,x:x+w]) for i in range(5)
            for x,y in [(max(0,-4*dx)+dx*i,max(0,-4*dy)+dy*i)]]


def cases(root,work):
    for dx in (0,8,12,16,18,19,20,21,22,23,24,25,26,27,28,30,32,34,36,40,48,56,64,72):
        for sign in (1,-1):
            for dy in (0,2):
                if dx or sign==1:
                    yield "pattern",0,dx*sign,dy,pan(dx*sign,dy)
    starts={}
    for row in load(work/"windows.csv"):
        # First selected window in the original eight recordings.
        if row["clip"] in ("17","1","19","14","2","3","7","21"):
            starts.setdefault(row["clip"],int(row["start"]))
    for clip,start,seq in clips(root,work,set(starts.items())):
        for dx,dy in ((16,0),(23,2),(-23,-2),(25,0),(31,2),(-36,0),(48,-3),(64,0)):
            yield clip,start,dx,dy,translated(seq[0],dx,dy)


def run(root,work,engine=None,mode=None):
    cv2.setNumThreads(2)
    from contextlib import ExitStack
    with ExitStack() as stack:
        cards={}
        for c in (1,0):
            methods=["two","verify","strict"] if engine else ["two","base","guard","pair","noinner"]
            if mode in ("split","fused"):methods=["two",mode]
            gpu=stack.enter_context(devices(engine or work,c,methods))
            f=stack.enter_context(((engine or work)/f"sweep-{c}.csv").open("x",newline="",buffering=1))
            w=csv.writer(f,lineterminator="\n")
            w.writerow("clip start dx dy card method sse l1 edge temporal versus_two".split())
            cards[c]=(gpu,w)
        for i,(clip,start,dx,dy,seq) in enumerate(cases(root,work)):
            if i%20==0:print(i,clip,start,dx,dy,flush=True)
            masks=[edge(t) for t in seq[1:-1]]
            for c,(gpu,w) in cards.items():
                for m,g in gpu.items():
                    pred=render(g,seq)
                    if m=="two":
                        two=pred
                        orig=scores(seq,two,masks)
                    dist=int(cv2.norm(two.reshape(-1,4),pred.reshape(-1,4),cv2.NORM_L1)) if m!="two" else 0
                    vals=scores(seq,pred,masks) if dist else orig
                    w.writerow([clip,start,dx,dy,c,m,*vals,dist])


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:4]),*sys.argv[4:])
