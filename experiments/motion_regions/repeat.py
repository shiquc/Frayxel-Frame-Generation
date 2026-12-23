"""Recheck the two highest observed costs, without mixing them into the first run."""
from itertools import islice, permutations
from pathlib import Path
import csv
import hashlib
import sys

import cv2
import numpy as np

from experiments.motion_regions.check import ROOT, endpoints, lookup
from experiments.bursts.scan import frames, rgba, variants


def run(clips, work, dest):
    with (ROOT/"experiments/game_library/tested.csv").open(encoding="utf8") as f:
        known = {r["id"]: r for r in csv.DictReader(f)}
    inputs = {}
    for clip, start in (("5", 144), ("16", 296)):
        path = clips/(clip+".mp4")
        row = known[clip]
        if lookup(row, start, start+4) != "EXACT" or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(path)
        stream = frames(path)
        inputs[clip, start] = endpoints(list(islice(stream, start, start+5)))
        stream.close()
    names = ("base", "local", "wide")
    orders = list(permutations(names))
    with dest.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("clip start n adapter method round flow_ms fusion_ms".split())
        for card in (0, 1):
            with variants(work, card, names, False) as gpus:
                for (clip, start), (a, b, out) in inputs.items():
                    originals = {}
                    for i in range(-12, 48):
                        for name in orders[i % 6]:
                            ms = rgba(gpus[name], a, b, 4, out)
                            if i == -12:
                                originals[name] = out.copy()
                            if min(ms) <= 0 or not np.array_equal(out, originals[name]):
                                raise ValueError((card, clip, name, i))
                            if i >= 0:
                                w.writerow([clip, start, 4, card, name, i, *ms])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(p).resolve() for p in sys.argv[1:]))
