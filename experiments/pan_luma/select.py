"""Rank horizontal motion from input footage only. Never inspect rendered errors."""
import csv
import hashlib
from pathlib import Path
import sys
import cv2
import numpy as np

from experiments.game_library.seen import lookup
from experiments.history.evaluate import SOURCES
from experiments.pan_luma.build import HERE, ROOT

LEDGER = HERE.parent/"game_library/tested.csv"


def inputs(root):
    with LEDGER.open(encoding="utf8") as f:
        ledger = {row["sha256"]: row for row in csv.DictReader(f)}
    clips = root/"frayxel-game-library"
    paths = [root/s for _,s,_ in SOURCES] + [root/"frayxel-gameplay-ab-20261213/clips/kena.mp4"]
    for row in ledger.values():
        if row["scan4_start_last_stride"]:
            name = row["id"]+".mp4"
            paths.append(clips/name if (clips/name).exists() else clips/"extra"/name)
    seen = set()
    for path in paths:
        row = ledger[hashlib.sha256(path.read_bytes()).hexdigest()]
        assert row["id"] not in seen
        seen.add(row["id"])
        yield path, row
    assert len(seen) == 26  # Fixed historical cohort, independent of new recordings.


def motion(seq):
    gray = [cv2.resize(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), (480,270),
                       interpolation=cv2.INTER_AREA) for x in seq]
    p = np.mgrid[20:260:20,20:470:20].reshape(2,-1)[::-1].T.copy().astype(np.float32)
    q = p.copy()
    valid = np.ones(len(p), bool)
    for a,b in zip(gray, gray[1:]):
        q,ok,err = cv2.calcOpticalFlowPyrLK(a,b,q,None,winSize=(17,17),maxLevel=3)
        valid &= ok.ravel().astype(bool) & (err.ravel()<22)
    if valid.sum()<20:
        return 0,0,0,0
    d = (q-p)[valid]
    x,y = np.median(d,axis=0)
    support = np.count_nonzero(np.linalg.norm(d-[x,y],axis=1)<max(2.5,abs(x)*.25))/len(p)
    # Report equivalent displacement at 1920x1080, even for smaller footage.
    return float(4*x),float(4*y),float(support),float(max(0,abs(x)-abs(y))*4*support)


def normal(bgr, hd):
    h,w = bgr.shape[:2]
    if hd:
        bgr = bgr[:h*9//16]
        w = min(w,1920)
        wh = (w,w*9//16)
    else:
        ratio = min(1,1280/max(h,w))
        wh = round(w*ratio),round(h*ratio)
    return cv2.cvtColor(cv2.resize(bgr,wh,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2RGB)


def run(root,work):
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    cv2.setNumThreads(2)
    with (work/"scan.csv").open("x",newline="") as f, (work/"windows.csv").open("x",newline="") as g:
        scan,sel = [csv.writer(s,lineterminator="\n") for s in (f,g)]
        fields = "clip start prior x y support rank".split()
        scan.writerow(fields)
        sel.writerow(fields+["group"])
        for path,row in inputs(root):
            clip = row["id"]
            hd = not row["scan4_start_last_stride"]
            seen = {}
            cap = cv2.VideoCapture(str(path))
            for start in range(0,int(row["frames"])-4,8):
                prior = lookup(row,start,start+4)
                raw = [cap.read()[1] for _ in range(5)]
                if raw[-1] is None: raise EOFError(path)
                for i in range(3): cap.grab()
                seen[start] = [clip,start,prior,*motion(raw)]
                scan.writerow(seen[start])
            cap.release()
            count = 12 if hd else 8
            chosen = {}
            for i in sorted(seen,key=lambda i:-seen[i][-1]):
                if all(abs(i-j)>=16 for j in chosen):
                    chosen[i]="ranked"
                    if len(chosen)==count: break
            for i in sorted(seen,key=lambda i:abs(i-int(row["frames"])//2)):
                if all(abs(i-j)>=16 for j in chosen):
                    chosen[i]="control"
                    if len(chosen)>=count+2: break
            for i in sorted(chosen):
                sel.writerow([*seen[i],chosen[i]])
            print(clip,len(seen),len(chosen),round(max(v[-1] for v in seen.values()),1),flush=True)


if __name__ == "__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
