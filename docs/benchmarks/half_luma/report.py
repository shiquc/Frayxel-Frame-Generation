"""Recompute v0.8.1 three-mode indices and verify matched comparisons."""
import csv
from pathlib import Path
from statistics import median, quantiles

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "results"


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def key(r):
    return tuple(r[k] for k in ("api", "card", "clip", "start", "n"))


def quality():
    ref = {(key(r), r["mode"]): r for r in read(ROOT.parent / "balanced/results/quality.csv")
           if r["clip"] not in ("size", "hdr")}
    rows = read(DATA / "parity.csv")
    assert len(rows) == len(set(map(key, rows))) == 312
    for r in rows:
        s, p = ref[key(r), "0"], ref[key(r), "3"]
        assert (r["std_crc"], r["bal_crc"]) == (s["new_crc"], s["balanced_crc"])
        assert (r["old_perf_crc"], r["old_sse"]) == (p["new_crc"], p["standard_sse"])
        if r["api"] == "d3d11":
            assert r["matches_trial"] == "1"
    std = sum(int(ref[key(r), "0"]["standard_sse"]) for r in rows)
    bal = sum(int(ref[key(r), "0"]["balanced_sse"]) for r in rows)
    print("Quality indices", std / bal, std / sum(int(r["new_sse"]) for r in rows))
    for card in ("1", "0", ""):
        for api in ("d3d11", "d3d12", "vk", ""):
            part = [r for r in rows if (not card or r["card"] == card) and (not api or r["api"] == api)]
            def delta(field):
                return 100 * (sum(int(r["new_"+field]) for r in part) /
                              sum(int(r["old_"+field]) for r in part) - 1)
            worst, where = max((100 * (int(r["new_sse"]) / int(r["old_sse"]) - 1), key(r))
                               for r in part if int(r["old_sse"]))
            print(card, api, f'{delta("sse"):+.4f}% {delta("edge"):+.4f}% {worst:+.2f}%', where)
    formats = read(DATA / "formats.csv")
    assert len(formats) == 126
    for r in formats:
        active = r["mode"] == "3" and min(int(r["width"]), int(r["height"])) >= 79
        assert bool(int(r["changed_bytes"])) == active


def speed():
    ratios = {2: [], 1: []}
    for card in (1, 0):
        times = {}
        for clip in (17, 3, 7):
            rows = read(DATA / f"timing-{card}-{clip}.csv")
            assert len(rows) == 480
            for r in rows:
                v = int(r["variant"])
                assert int(r["half"]) == (v == 1) and int(r["adapter"]) == card
                times.setdefault((clip, int(r["multiplier"]), v), []).append(float(r["total_ms"]))
        for n in range(2, 7):
            cells = []
            for v in (0, 2, 1):
                samples = []
                for c in (17, 3, 7):
                    t = times[c, n, v]
                    assert len(t) == 32
                    samples.extend(t)
                    if v:
                        ratios[v].append(median(times[c, n, 0]) / median(t))
                p95 = quantiles(samples, n=100, method="inclusive")[94]
                cells.append(f"{median(samples):.3f} / {p95:.3f}")
            print("|", "T600" if card else "AMD", "|", str(n)+"×", "|", " | ".join(cells), "|")
    for v, values in ratios.items():
        print(v, min(values), median(values), max(values), median(values[:15]), median(values[15:]))


if __name__ == "__main__":
    quality()
    speed()
