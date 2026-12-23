"""Expand fast input windows to the preceding and following 4x batches."""
from pathlib import Path
import csv
import sys
from contextlib import ExitStack
import cv2
from experiments.pan_luma.select import inputs, normal, motion, lookup
from experiments.pan_luma.real import load, scores, edge
from experiments.pan_luma.probe import devices, render


def fast(row):
    x,y,s = (float(row[k]) for k in ("x","y","support"))
    return abs(x)>=48 and abs(x)>2*abs(y) and s>=.25


def windows(root,work):
    existing = {(r["clip"],int(r["start"])) for r in load(work/"windows.csv")}
    pool = [r for r in load(work/"scan.csv") if fast(r)]
    for path,row in inputs(root):
        clip = row["id"]
        starts = {int(r["start"])+offset for r in pool if r["clip"]==clip for offset in (-4,0,4)}
        starts = sorted(i for i in starts if (clip,i) not in existing and 0<=i<int(row["frames"])-4)
        if not starts: continue
        cap=cv2.VideoCapture(str(path))
        pos=0
        try:
            for i in starts:
                prior=lookup(row,i,i+4)
                while pos<i:
                    if not cap.grab():raise EOFError(path)
                    pos+=1
                raw=[raw[-1]] if pos==i+1 else []
                raw.extend(cap.read()[1] for j in range(i+5-pos))
                pos=i+5
                if raw[-1] is None: raise EOFError(path)
                stats=motion(raw)
                seq=[cv2.cvtColor(normal(t,not row["scan4_start_last_stride"]),cv2.COLOR_RGB2RGBA) for t in raw]
                yield [clip,i,prior,*stats,"adjacent"],seq
        finally:
            cap.release()


def run(root,work):
    cv2.setNumThreads(2)
    with ExitStack() as stack:
        def table(name,cols):
            f=stack.enter_context((work/(name+".csv")).open("x",newline="",buffering=1))
            w=csv.writer(f,lineterminator="\n")
            w.writerow(cols.split())
            return w
        ledger=table("adjacent","clip start prior x y support rank group")
        cards={}
        for c in (1,0):
            cards[c]=(stack.enter_context(devices(work,c,["two","base","guard"])),
                      table(f"follow-{c}","clip start n card method width height sse l1 edge temporal versus_two"))
        for i,(r,seq) in enumerate(windows(root,work)):
            ledger.writerow(r)
            masks=[edge(t) for t in seq[1:-1]]
            if i%10==0:print(i,r[:2],flush=True)
            for c,(gpu,w) in cards.items():
                for m,g in gpu.items():
                    out=render(g,seq)
                    if m=="two":
                        two=out
                        orig=scores(seq,two,masks)
                    d=int(cv2.norm(two.reshape(-1,4),out.reshape(-1,4),cv2.NORM_L1)) if m!="two" else 0
                    vals=scores(seq,out,masks) if d else orig
                    w.writerow([*r[:2],4,c,m,seq[0].shape[1],seq[0].shape[0],*vals,d])


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
