"""Repeat the built-in mixed-luma option against default in isolation."""
import csv
from pathlib import Path
import sys

import cv2

from experiments.precision.check import ROOT, hd, measure, profile, variants


def confirm(root, work, dest):
    if ROOT in (dest, *dest.parents):
        raise ValueError("Save crops outside the repository")
    dest.mkdir(parents=True)
    with (work/"data/quality.csv").open() as f:
        scores = {(r["clip"], int(r["start"]), int(r["n"]), int(r["adapter"]), r["method"]):
                  int(r["sse"]) for r in csv.DictReader(f)}

    class Check:
        def writerow(self, row):
            if scores[tuple(row[:5])] != row[9]:
                raise ValueError(row[:5])

    with (dest/"confirm.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("clip start n adapter method round flow_ms fusion_ms".split())
        for card in (0, 1):
            with variants(work, card, ("base", "mixed"), False) as gpus:
                g = gpus["mixed"]
                if g.lib.fxSetLumaMode(g.handle, 2):
                    raise RuntimeError(g.lib.fxLastError())
                for clip, start, seq, timed in hd(root):
                    n = len(seq)-1
                    if timed:
                        profile((clip, start, n, card), seq, gpus, writer)
                    if timed or (card == 1 and (clip, start, n) in
                                 (("3", 188, 4), ("7", 272, 4), ("17", 68, 3))):
                        measure(clip, start, seq, False, card, gpus,
                                {"quality": Check(), "regions": csv.writer(sys.stdout)}, dest, {})


if __name__ == "__main__":
    cv2.setNumThreads(2)
    confirm(*(Path(s).resolve() for s in sys.argv[1:]))
