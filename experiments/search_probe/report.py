"""Paired comparisons. Report pooled errors separately from median GPU changes."""
import argparse
import csv
from pathlib import Path

import numpy as np


def load(folder, card, test):
    with (folder / f"{test}-{card}.csv").open(newline="") as f:
        data = list(csv.DictReader(f))
    names = ("base", "guard") if folder.name == "guard" else ("base", "color", "axis")
    return {m: [r for r in data if r["method"] == m] for m in names}


def report(folder, card):
    for test, keys, fields in [
        ("games", "group case width n", "sse extra missing temporal"),
        ("rotation", "group case width n", "sse extra missing temporal"),
        ("chroma", "seed shift contrast", "foreground edge full"),
        ("objects", "seed camera speed", "wide thin exposed common"),
        ("hand", "width axis step blur", "iou digits_mae"),
        ("pans", "seed dx dy", "sse_full sse_center"),
        ("timing", "case width n round", "flow fusion"),
        ("active", "case width n round", "flow fusion"),
    ]:
        if folder.name == "guard" and test in ("hand", "chroma", "objects"):
            continue
        data = load(folder, card, test)
        ids = [tuple(r[k] for k in keys.split()) for r in data["base"]]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError(test)
        print(card, test, fields)
        def group(r):
            if test == "chroma":
                return r["contrast"]
            if test == "pans":
                x, y = abs(int(r["dx"])), abs(int(r["dy"]))
                return "vertical" if not x else "horizontal" if not y else "diagonal" if x==y else "other"
            return r.get("group", "all")
        for name in list(data)[1:]:
            if ids != [tuple(r[k] for k in keys.split()) for r in data[name]]:
                raise ValueError((test, name))
            arr = np.array([[[float(r[k]) for k in fields.split()] for r in data[m]] for m in ("base", name)])
            if test in ("timing", "active"):
                cases = np.array([" ".join(k[:-1]) for k in ids])
                pct = []
                for case in sorted(set(cases)):
                    samples = arr[:, cases==case].sum(axis=2)
                    if samples.shape != (2, 24) or not np.all(samples > 0):
                        raise ValueError(case)
                    a, b = np.percentile(samples, [50, 95], axis=1).T
                    pct.append(100*(b/a-1))
                    if test == "active":
                        print(name, case, "P50/P95 delta", pct[-1].round(3))
                print(name, "P50/P95 medians", np.median(pct, axis=0).round(3), "P50 range",
                      np.round(np.percentile(np.array(pct)[:, 0], [0,100]), 3))
                continue
            labels = np.array([group(r) for r in data["base"]])
            for label in sorted(set(labels)):
                a, b = arr[:, labels==label]
                d = b[:, 0]-a[:, 0]
                x, y = a.sum(axis=0), b.sum(axis=0)
                if test == "hand":
                    print(name, "mean", x/len(a), y/len(a))
                else:
                    pct = np.divide(100*(y-x), x, out=np.where(y==0, 0., np.nan), where=x!=0)
                    print(name, label, len(a), "lower/higher", int(sum(d<0)), int(sum(d>0)), pct.round(5))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("results", type=Path)
    args = p.parse_args()
    for card in (1, 0):
        report(args.results, card)
        if (args.results / "guard").is_dir():
            report(args.results / "guard", card)
