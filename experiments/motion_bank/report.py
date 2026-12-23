"""Recalculate measurements and check the paired controls from CSV only."""
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np

from experiments.motion_regions.report import read, report, summarize, timings, delta


def compare(path, card):
    control = read(path/"control.csv", card)
    times = read(path/"timing.csv", card)
    cols = ("sse", "edge_l1", "extra", "missing", "temporal", "bad")
    for group, n, count, fixed in [("hd", 2, 36, 4), ("hd", 4, 36, 4), ("hd", 3, 1, 0), ("main", 4, 54, 5)]:
        print("control", card, group, n, *cols)
        values = defaultdict(dict)
        for row in read(path/group/"quality.csv", card):
            if int(row["n"]) == n:
                values[row["method"]][row["clip"], row["start"]] = [int(row[k]) for k in cols]
        checks = set()
        for r in control:
            if r["group"] != group or int(r["n"]) != n:
                continue
            key = r["clip"], r["start"]
            data = [int(r[k]) for k in cols]
            m = r["method"]
            if m != "direct":
                if values[m][key] != data:
                    raise ValueError(("control mismatch", card, key))
                checks.add((key, m))
            else:
                values[m][key] = data
        keys = sorted(values["base"])
        if len(keys) != count or len(checks) != 2*fixed:
            raise ValueError("unexpected sample count")
        arrays = {m: np.array([rows[k] for k in keys]) for m, rows in values.items()}
        for ref, method in [("base","direct"), ("single","layers"), ("direct","bold")]:
            a, b = arrays[ref], arrays[method]
            diff = b[:,1]-a[:,1]
            print(ref, "->", method, delta(b.sum(0),a.sum(0)), "edge wins/losses/ties",
                  (diff<0).sum(), (diff>0).sum(), (diff==0).sum())
        if fixed:
            timings([r for r in times if r["group"] == group and int(r["n"]) == n],
                    fixed, {"base", "direct", "bold"})
    roi = read(path/"hd/regions.csv", card)+read(path/"fixed.csv", card)
    for region in ("head","shoulder","axe","border","rope"):
        print(region)
        summarize([r for r in roi if r["region"] == region], ("l1","bad"),
                  3 if region in ("border","rope") else 2)
    summarize(read(path/f"control-objects-{card}.csv", card),
              ("wide","thin","exposed","common"), 18)


def potential(path):
    rows = read(path/"potential.csv", 1)
    for group, n, size in [("hd",4,12), ("hd",3,1), ("main",4,5)]:
        q = {(r["clip"],r["start"]): int(r["sse"]) for r in read(path/group/"quality.csv",1)
             if r["method"] == "base" and int(r["n"]) == n}
        for side in (8,4,1):
            subset = [r for r in rows if r["group"] == group and int(r["n"]) == n and int(r["side"]) == side]
            pairs = defaultdict(int)
            for r in subset:
                pairs[r["clip"],r["start"]] += int(r["base_sse"])
            if len(pairs) != size or len(subset) != size*(n-1) or any(q[k] != v for k,v in pairs.items()):
                raise ValueError("Mismatched offline controls")
            base, primary, both, cells, fwd, rev = [sum(int(r[k]) for r in subset) for k in
                ("base_sse","primary_sse","both_sse","cells","alternate_fwd","alternate_rev")]
            print(group, n, side, "distinct %", round(50*(fwd+rev)/cells,3),
                  "SSE reduction % primary, both, incremental vs base",
                  np.round(100*np.array([base-primary, base-both, primary-both])/base, 4))
        for name in ("direct", "bold"):
            results = read(path/"control.csv" if name == "direct" else path/group/"quality.csv",1)
            matched = [r for r in results if r.get("group", group) == group and int(r["n"]) == n
                       and r["method"] == name and (r["clip"],r["start"]) in pairs]
            if len(matched) != size:
                raise ValueError(name)
            print(group, n, name, "online reduction %",
                  round(100*(1-sum(int(r["sse"]) for r in matched)/base), 4))


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name("results")
    for card in (1, 0):
        for group in ("hd", "main"):
            report(path/group, card)
        compare(path, card)
    potential(path)
