"""Audit the DXGI present IDs and measure time in ms, without treating submission as display."""
import argparse
import csv
from pathlib import Path
from statistics import median
from math import ceil, isfinite
import sys


def stats(values, name):
    x = sorted(values)
    return {name+"_p50": round(median(x), 3) if x else "",
            name+"_p95": round(x[ceil(len(x)*.95)-1], 3) if x else ""}


def summarize(path):
    with path.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if int(r["index"]) >= 0]
    if not rows:
        raise ValueError("No samples after warmup")
    first = rows[0]
    n, fast, freq = (int(first[k]) for k in ("n", "fast", "hz_qpc"))
    if not (1 <= n <= 6 and fast in (0, 1) and freq > 0 and len(rows)%n == 0):
        raise ValueError("Invalid mode or incomplete batch")
    gpu, obs, clocks = [], [], []
    for i, r in enumerate(rows):
        batch, slot = divmod(i, n)
        if (int(r["index"]) != i or int(r["present_id"]) != int(first["present_id"])+i or
                int(r["batch"]) != int(first["batch"])+batch or int(r["slot"]) != slot+1 or
                any(r[k] != first[k] for k in ("n","fast","hz_qpc"))):
            raise ValueError(f"Invalid submission at {i}")
        if n > 1 and not slot and float(r["gpu_ms"]) >= 0:
            value = float(r["gpu_ms"])
            if not isfinite(value):
                raise ValueError("Invalid GPU timing")
            gpu.append(value)
        if r["display_refresh"]:
            refresh = int(r["display_refresh"])
            sync, qpc = int(r["sync_refresh"]), int(r["sync_qpc"])
            if obs and refresh <= obs[-1][1]:
                raise ValueError("Non-monotonic display statistics")
            obs.append((i, refresh))
            if qpc > 0 and sync == refresh:
                clocks.append((i, qpc))
    if len(obs)<2 or len(clocks)<2:
        raise ValueError("Insufficient confirmed display timestamps")
    # A missing sample could be an unobserved present. Do not call it a dropped frame.
    ms = 1000/freq
    delays = [(qpc-int(rows[i]["start_qpc"]))*ms for i, qpc in clocks]
    intervals = [(t-u)*ms for (i,u),(j,t) in zip(clocks,clocks[1:]) if j==i+1]
    if not intervals or min(intervals)<=0 or min(delays)<0:
        raise ValueError("Invalid clock sequence")
    gaps = [b-a for (i,a),(j,b) in zip(obs,obs[1:]) if i+1==j]
    # One visible image per refresh at sync interval 1. Where polling skipped
    # IDs, count only the minimum that cannot fit in the available refreshes.
    min_skips = sum(max(0, (j-i)-(b-a)) for (i,a),(j,b) in zip(obs,obs[1:]))
    late_first = sum(b-a>1 and j%n==0 for (i,a),(j,b) in zip(obs,obs[1:]) if i+1==j)
    clock = dict(clocks)
    spread = [(clock[i+n-1]-clock[i])*ms for i in range(0,len(rows),n)
              if i in clock and i+n-1 in clock]
    span = clocks[-1][1]-clocks[0][1]
    return dict(run=path.stem, n=n, fast=fast, submitted=len(rows), confirmed=len(obs),
                aligned=len(clocks), intervals=len(intervals), adjacent=len(gaps),
                extra_refresh=sum(d-1 for d in gaps), late_first=late_first,
                worst_refresh=max(gaps), min_skips=min_skips,
                fps=round((len(rows)-1)*freq/span,3) if len(clocks)==len(rows) else "",
                **stats(intervals,"interval"), max_ms=round(max(intervals),3),
                batches=len(gpu), **stats(gpu,"gpu"),
                **stats(spread,"first_to_original"),
                **stats([d for (i,_),d in zip(clocks,delays) if i%n==0],"first"),
                **stats([d for (i,_),d in zip(clocks,delays) if i%n==n-1],"original"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="Directory containing only present logs")
    args = p.parse_args()
    for j, path in enumerate(sorted(args.folder.glob("*.csv"))):
        result = summarize(path)
        if not j:
            writer = csv.DictWriter(sys.stdout, result.keys(), lineterminator="\n")
            writer.writeheader()
        writer.writerow(result)
    if not list(args.folder.glob("*.csv")):
        p.error("No CSV files")
