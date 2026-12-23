"""Reuse the registered regression suite and add a tie/size boundary check."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.middle_screen.build import METHODS
from experiments.sparse_candidates.check import endpoints, rgba, run, variants


def stress(work, dest):
    # Eight-pixel repeats and flat bands make equal-cost candidates common.
    # The first intermediate level changes search radius above 400 pixels.
    with (dest/"stress.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("adapter width height n shift method changed max_delta".split())
        for card in (1, 0):
            with variants(work, card, METHODS, False) as gpus:
                for width in (799, 800, 801, 802, 1601, 1919):
                    h = (width*9//16) | 1
                    y, x = np.indices((h, width), dtype=np.int32)
                    v = np.where((y//48) % 3 == 0, 96, 50+140*((x//4+y//8) % 2))
                    v[(x % 127 < 3) & (y % 89 < 54)] = 230
                    im = cv2.cvtColor(v.astype(np.uint8), cv2.COLOR_GRAY2RGB)
                    for n, shift in ((2, 0), (3, 3), (5, -7), (6, 18)):
                        other = np.roll(im, (shift//2, shift), axis=(0, 1))
                        a, b, out = endpoints([im]*n + [other])
                        for name, gpu in gpus.items():
                            rgba(gpu, a, b, n, out)
                            if name == "base":
                                ref = out.copy()
                                if shift == 0 and not np.all(ref == a):
                                    raise ValueError("Static reference changed")
                            changed = peak = 0
                            if not np.array_equal(out, ref):
                                delta = cv2.absdiff(out.reshape(-1, 4), ref.reshape(-1, 4))
                                changed = np.count_nonzero(delta.max(axis=1))
                                peak = int(delta.max())
                            w.writerow([card, width, h, n, shift, name, changed, peak])


if __name__ == "__main__":
    root, work, dest = (Path(p).resolve() for p in sys.argv[1:4])
    cv2.setNumThreads(2)
    for part in sys.argv[4:] or ("hd2", "hd4", "confirm", "main", "stress"):
        if part == "stress":
            dest.mkdir(parents=True, exist_ok=True)
            stress(work, dest)
        else:
            run(root, work, dest/part, part, METHODS, 12 if part == "confirm" else 24)
