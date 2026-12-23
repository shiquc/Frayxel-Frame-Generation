"""Recompute paired changes, verify splits and compare to earlier pure-GPU controls."""
import csv
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
BANK = HERE.parent/"motion_bank/results"
FIELDS = "sse l1 edge_l1 extra missing temporal bad seam within".split()


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def key(row):
    return row["adapter"],row["clip"],int(row["start"]),int(row["n"])


def sums(rows,columns):
    return np.array([sum(int(r[field]) for r in rows) for field in columns],np.float64)


def summary(rows):
    base = {key(r):r for r in rows if r["method"]=="base"}
    for name in dict.fromkeys(r["method"] for r in rows if r["method"]!="base"):
        batch = [r for r in rows if r["method"]==name]
        controls = [base[key(r)] for r in batch]
        if len(set(map(key,batch)))!=len(batch):
            raise ValueError("duplicate windows")
        delta = 100*(sums(batch,FIELDS)/sums(controls,FIELDS)-1)
        diffs = np.array([int(r["sse"])-int(b["sse"]) for r,b in zip(batch,controls)])
        print(name,len(batch), np.round(delta,3), "SSE wins/losses/ties", (diffs<0).sum(),
              (diffs>0).sum(), (diffs==0).sum(), "fix/harm", sums(batch,("recover","harm")).astype(int))


def report(root):
    q = read(root/"quality.csv")
    other = read(root/"controls.csv")
    train = read(root/"manifest-1.csv")
    known = {key(r):r for group in ("main","hd") for r in read(BANK/group/"quality.csv") if r["method"]=="base"}
    allrows = train+read(root/"manifest-0.csv")
    train_clips = {r["clip"] for r in train if r["split"]=="train"}
    expected = {key(r) for r in allrows if r["split"]!="train"}
    if len(expected)!=142 or len(train_clips)!=12 or any(k[1] in train_clips for k in expected):
        raise ValueError("Unexpected split")
    for name in ("base","primary","context","local","hard","repeat"):
        if {key(r) for r in q if r["method"]==name}!=expected:
            raise ValueError(name)
    targets = {k for k in expected if k[0]=="0"}
    for name in ("uniform","guard"):
        if any(r["adapter"]!="1" for r in other) or {("0",*key(r)[1:]) for r in other if r["method"]==name}!=targets:
            raise ValueError(name)
    for r in q:
        if r["method"]=="base" and any(r[k]!=known[key(r)][k] for k in FIELDS[:7]):
            raise ValueError(("baseline",key(r)))
    for r in allrows:
        if r["sse"]!=known[key(r)]["sse"]:
            raise ValueError(key(r))
    print("Baseline metrics verified.",*FIELDS)
    for card in ("1","0"):
        for season,n in (("test",4),("hd",4),("hd",2),("hd",3)):
            def match(r):
                return r["adapter"]==card and r["split"]==season and r["n"]==str(n)
            print("group",card,season,n)
            rows = list(filter(match,q))
            summary(rows)
            if card=="1":
                subset = list(filter(match,other))
                keys = {key(r) for r in subset}
                print("matched follow-up")
                summary([r for r in rows if key(r) in keys and r["method"] in ("context","base")]+subset)
                for clip in sorted({r["clip"] for r in rows}):
                    part = [r for r in rows if r["clip"]==clip]
                    ref,trial = [sums([r for r in part if r["method"]==name], FIELDS)
                                 for name in ("base","context")]
                    print(clip,np.round(100*(trial/ref-1),2))
    roi = read(root/"regions.csv")
    for region in ("head","shoulder","axe","border","rope"):
        a,b = [sums([r for r in roi if r["adapter"]=="1" and r["region"]==region and r["method"]==name],
                    ("l1","bad")) for name in ("base","context")]
        print(region,np.round(100*(b/a-1),3))
    p = [r for r in read(root/"profile.csv") if r["adapter"]=="1" and r["split"]=="hd"]
    print("1080p profile medians",np.median([[float(r[k]) for k in
          ("mix","secondary","features_ms","network_ms","blend_ms")] for r in p],0))
    oracle = read(BANK/"potential.csv")
    keys = {key(r) for r in q if r["adapter"]=="1" and r["split"]=="hd" and r["n"]=="4"
            and int(r["start"]) in (188,240,272)}
    truth = [r for r in oracle if r["group"]=="hd" and r["n"]=="4" and r["side"]=="8"]
    base = sum(int(r["base_sse"]) for r in truth)
    for name in ("base","bold","context"):
        data = (q if name=="context" else read(BANK/"hd/quality.csv"))
        rows = [r for r in data if r["method"]==name and key(r) in keys]
        total = sum(int(r["sse"]) for r in rows)
        if len(rows)!=12 or (name=="base" and total!=base):
            raise ValueError(name)
        print("12-window SSE reduction",name,round(100*(1-total/base),4))


if __name__=="__main__":
    report(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/"results")
