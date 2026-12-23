"""Validate a detail check against the previous two-level exports, including adjacent pans."""
from contextlib import ExitStack
from pathlib import Path
import csv
import sys
import cv2
from experiments.pan_luma.follow import windows
from experiments.pan_luma.probe import devices,render
from experiments.pan_luma.real import clips,load,edge,scores


def cases(root,work):
    for clip,start,seq in clips(root,work):
        yield clip,start,seq
        yield clip,start,seq[:3]
    for row,seq in windows(root,work):
        yield row[0],row[1],seq


def run(root,work,engine,card,method):
    cv2.setNumThreads(2)
    original = { (a["clip"],int(a["start"]),int(a["n"])):a for tag in ("real","follow")
                for a in load(work/f"{tag}-{card}.csv") if a["method"]=="two"}
    with devices(engine,card,["two",method]) as gpus, (engine/f"check-{method}-{card}.csv").open(
            "x",newline="",buffering=1) as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow("clip start n card method width height sse l1 edge temporal versus_two".split())
        for i,(clip,start,seq) in enumerate(cases(root,work)):
            n=len(seq)-1
            prior=original.pop((clip,start,n))
            if i%100==0:print(card,i,clip,start,flush=True)
            a,b=[render(g,seq) for g in gpus.values()]
            diff=int(cv2.norm(a.reshape(-1,4),b.reshape(-1,4),cv2.NORM_L1))
            vals=[int(prior[k]) for k in ("sse","l1","edge","temporal")]
            if diff or i%25==0:
                bands=[edge(t) for t in seq[1:-1]]
                if scores(seq,a,bands)!=vals: raise ValueError((clip,start,n))
                vals=scores(seq,b,bands)
            w.writerow([clip,start,n,card,method,seq[0].shape[1],seq[0].shape[0],*vals,diff])
    if original: raise ValueError("incomplete")


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:4]),int(sys.argv[4]),sys.argv[5])
