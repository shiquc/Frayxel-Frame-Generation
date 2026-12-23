"""Profile the official baseline, two-level storage and ambiguity verification."""
from pathlib import Path
from contextlib import ExitStack
import csv
import sys
import cv2
from experiments.pan_luma.probe import devices,pan
from experiments.pan_luma.real import clips
from experiments.luma_layers.check import extra,profile


def inputs(root,work):
    for clip,start,seq,_ in extra(root):
        if start==380 and seq[0].shape[1]==1920:
            yield clip,start,seq
    for clip,start,seq in clips(root,work,{("17",64),("1",32),("19",240),("14",480)}):
        for n in (2,4):
            yield clip,start,[cv2.cvtColor(t,cv2.COLOR_RGBA2RGB) for t in seq[:n+1]]
    for dx,dy in ((23,2),(19,0)):
        yield "pattern",dx,[cv2.cvtColor(t,cv2.COLOR_RGBA2RGB) for t in pan(dx,dy)]


def run(root,work,engine,method,repeat=False):
    cv2.setNumThreads(2)
    with ExitStack() as stack:
        cards={c:stack.enter_context(devices(engine,c,["base","two",method])) for c in (1,0)}
        f=stack.enter_context((engine/("repeat.csv" if repeat else f"time-{method}.csv")).open("x",newline="",buffering=1))
        w=csv.writer(f,lineterminator="\n")
        w.writerow("clip start n card method round flow_ms fusion_ms".split())
        for clip,start,seq in inputs(root,work):
            assert seq[0].shape==(1080,1920,3)
            print(clip,start,len(seq)-1,flush=True)
            for c,gpu in cards.items():
                key=(clip,start,len(seq)-1,c)
                if repeat:
                    if method=="verify":
                        if clip!="pattern" or c!=0:
                            continue
                        profile(key,seq,gpu,w,64)
                        continue
                    if key not in {("17",380,4,0),("14",380,4,0),("2",380,4,0),
                                   ("14",480,4,0),("1",32,2,1),("19",380,2,1)}:
                        continue
                profile(key,seq,gpu,w,96 if repeat else 24)


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:4]),sys.argv[4],"--repeat" in sys.argv[5:])
