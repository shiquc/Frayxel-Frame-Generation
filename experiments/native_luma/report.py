"""Validate counts, matches and parity before reporting paired GPU and quality deltas."""
from pathlib import Path
import sys

import numpy as np

from experiments.native_luma.build import APIS, HERE
from experiments.luma_layers.report import load, pct, score, subset

METHODS = ("base", "two")
FIELDS = "sse l1 edge_l1 extra missing temporal bad".split()


def timings(data, api, card, n):
    rows = [r for r in data if r["api"] == api]
    values = []
    for m in METHODS:
        groups = {}
        for r in subset(rows, card, n, m):
            groups.setdefault(r["clip"], []).append((int(r["round"]), float(r["ms"])))
        rounds = [i for i in range(40) if (i%4 in (1,2)) == (m == "base")]
        if len(groups) != 7 or any([i for i, _ in records] != rounds for records in groups.values()):
            raise ValueError((api, card, n, m))
        if m == "base":
            order = sorted(groups)
        values.append(np.array([[t for _, t in groups[k]] for k in order]))
    a, b = values
    if not ((a > 0).all() and (b > 0).all()):
        raise ValueError("timing")
    delta = pct(np.median(b, 1), np.median(a, 1))
    tail = pct(np.percentile(b, 95, axis=1), np.percentile(a, 95, axis=1))
    print(api, card, n, "P50/P95 ms", *np.round(np.percentile(a, (50,95)), 4),
          *np.round(np.percentile(b, (50,95)), 4), "paired %", round(np.median(delta), 3),
          "range", np.round([min(delta), max(delta)], 3), "P95 %", round(np.median(tail), 3),
          "faster P50/P95", (delta < 0).sum(), (tail < 0).sum())


def quality(folder, card):
    rows, audit = load(folder, "quality"), load(folder, "audit")
    cols = ("clip", "start", "n", "adapter", "method")
    keys = [tuple(r[k] for k in cols) for r in rows]
    if (len(keys) != 350 or len(set(keys)) != len(keys)
            or keys != [tuple(r[k] for k in cols) for r in audit]):
        raise ValueError(folder)
    comparisons = [r for r in audit if r["probe_equal"]]
    if len(comparisons) != 14 or any(r["probe_equal"] != "1" for r in comparisons):
        raise ValueError(("timed output", folder))
    for n, count in ((2,60), (3,1), (4,114)):
        score(rows, card, n, METHODS, count, FIELDS)
    print("V2 image bytes", [sorted({int(r["image_bytes"]) for r in audit
                                  if r["method"] == m and r["start"] == "380" and r["clip"] != "21"})
                             for m in METHODS])


def series(folder, api, card):
    rows = load(folder, f"series-{api}-{card}")
    if len(rows) != 1392 or any(int(r["nonendpoint"]) != int(r["n"])-1 for r in rows):
        raise ValueError(("series", api, card))
    for n in range(2, 7):
        score(rows, card, n, METHODS, 4*(120//n), ["sse","l1","dark","bright"], "scene")
    for m in METHODS:
        group = [r for r in rows if r["method"] == m]
        print(m, "batches, nonendpoint, eligible, dark, bright", len(group),
              *(sum(int(r[k]) for r in group) for k in ("nonendpoint","eligible","dark","bright")))


def report(folder):
    data = load(folder, "timing")
    tests, parity = load(folder, "api"), load(folder, "parity")
    probes = load(folder, "probes")
    if (len(data), len(tests), len(parity), len(probes)) != (2240, 16, 160, 56):
        raise ValueError("Incomplete run")
    for api in APIS:
        for card in (1, 0):
            for n in (2,4):
                timings(data, api, card, n)
            dest = folder/f"{api}-{card}"
            quality(dest, card)
            probe_keys = ("clip", "start", "n", "crc32")
            expected = {tuple(r[k] for k in probe_keys) for r in probes
                        if r["api"] == api and int(r["adapter"]) == card}
            actual = {tuple(r[k] for k in probe_keys) for r in load(dest, "audit")
                      if r["probe_equal"] == "1" and r["method"] == "two"}
            if expected != actual or len(expected) != 14:
                raise ValueError(("probe", api, card))
            series(folder, api, card)
            group = [r for r in tests if r["api"] == api and int(r["adapter"]) == card]
            expected = {(m, test) for m in METHODS for test in ("realtime", "resize")}
            if {(r["method"], r["test"]) for r in group if not int(r["exit_code"])} != expected:
                raise ValueError(("interface", api, card))
            for mode, count in (("performance",16), ("hdr10",18), ("scrgb",6)):
                group = [r for r in parity if r["mode"] == mode and r["api"] == api
                         and int(r["adapter"]) == card]
                if (len({(r["clip"], r["start"], r["n"]) for r in group}) != count
                        or any(int(r["changed_bytes"]) or r["base_crc32"] != r["two_crc32"]
                               for r in group)):
                    raise ValueError((mode, api, card))
            print("API and unchanged paths passed", api, card)


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE/"results")
