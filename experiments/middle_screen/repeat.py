"""Compare only the incremental change, with balanced order and longer warmup."""
import csv
from itertools import permutations
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.sparse_budget.check import endpoints, full_hd, rgba, variants


def repeat(root, work, dest):
    names = ("split", "rows", "ring", "small")
    orders = list(permutations(names))
    dest.mkdir(exist_ok=True, parents=True)
    inputs = list(full_hd(root, 2))
    with (dest/"repeat.csv").open("w", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow("adapter clip start round position method flow_ms fusion_ms".split())
        for card in (0, 1):
            with variants(work, card, names, False) as gpus:
                for clip, start, seq, _ in reversed(inputs):
                    print(card, clip, start, flush=True)
                    a, b, out = endpoints(seq)
                    rgba(gpus["split"], a, b, 2, out)
                    ref = out.copy()
                    for i in range(-24, 48):
                        for pos, method in enumerate(orders[i % len(orders)]):
                            ms = rgba(gpus[method], a, b, 2, out)
                            if min(ms) <= 0 or not np.array_equal(out, ref):
                                raise ValueError((card, clip, i, method))
                            if i >= 0:
                                table.writerow([card, clip, start, i, pos, method, *ms])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    repeat(*(Path(p).resolve() for p in sys.argv[1:]))
