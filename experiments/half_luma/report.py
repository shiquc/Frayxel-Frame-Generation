"""Recalculate paired speed ratios and errors. No GPU or recordings needed."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median, quantiles
import sys


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def timing(folder):
    samples = defaultdict(list)
    for f in sorted(folder.glob("timing-*.csv")):
        _, card, clip = f.stem.split("-")
        rows = read(f)
        assert len(rows) == 800
        for row in rows:
            v = int(row["variant"])
            assert row["adapter"] == card and int(row["half"]) == int(v != 0)
            samples[int(card), clip, int(row["multiplier"]), v].append(float(row["total_ms"]))
    assert len(samples) == 150 and all(len(s) == 32 for s in samples.values())
    print("card variant 2x..6x time saved %, median time saved %, speed vs perf / standard, range %")
    for card in (1, 0, None):
        for v in (2, 3, 4):
            ratios, vs_std = [], []
            rates = []
            for n in range(2,7):
                group = []
                for (i, clip, rate, variant), values in samples.items():
                    if rate != n or variant != v or card not in (None,i):
                        continue
                    group.append(median(values)/median(samples[i,clip,n,1]))
                    vs_std.append(median(samples[i,clip,n,0])/median(values))
                rates.append(round(100*(1-median(group)),2))
                ratios.extend(group)
            print(card,v,rates,round(100*(1-median(ratios)),3),round(median(1/x for x in ratios),4),
                  round(median(vs_std),4),round(100*(1-max(ratios)),2),round(100*(1-min(ratios)),2))
    for card in (1,0):
        for n in (2,4,6):
            def stats(v):
                a = [t for (i,c,r,b),vals in samples.items() if (i,r,b)==(card,n,v) for t in vals]
                return "%.4f/%.4f" % (median(a),quantiles(a,n=100,method="inclusive")[94])
            print(card,n,"P50/P95 ms",*(stats(v) for v in (1,4,3,2)))


def quality(folder):
    rows = read(folder/"quality.csv")
    data = defaultdict(dict)
    for r in rows:
        data[r["card"],r["clip"],r["start"],r["n"]][r["method"]] = r
    assert all(len(g)==4 for g in data.values())
    print("card group variant count SSE% L1% edge% temporal% worst% case #over1%")
    for card in ("1","0",None):
        for mode in ("main","real","pan","synthetic"):
            def accept(r):
                if mode=="real":
                    return r["group"] != "synthetic"
                if mode=="pan":
                    return r["n"]=="4" and r["pan"]=="1"
                return r["group"]==mode
            selected = [g for k,g in data.items() if card in (None,k[0]) and accept(g["perf"])]
            if not selected:
                continue
            for m in ("all","mixed","fused"):
                def total(method,key):
                    return sum(int(g[method][key]) for g in selected)
                metrics = [round(100*(total(m,k)/total("perf",k)-1),4) for k in ("sse","l1","edge","temporal")]
                changes = [(100*(int(g[m]["sse"])/max(1,int(g["perf"]["sse"]))-1),
                            "/".join(g[m][k] for k in ("clip","start","n"))) for g in selected]
                high,key = max(changes)
                print(card,mode,m,len(selected),*metrics,round(high,3),key,sum(d>1 for d,_ in changes))


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/"results"
    timing(folder)
    quality(folder)
