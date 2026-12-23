"""Fixed real-game sequences. Exercise actual V2 history, including 5x and 6x."""
from pathlib import Path
import csv
import sys

import cv2
import numpy as np

from experiments.native_luma.check import APIS, pair
from experiments.luma_layers.replay import (BOXES, COUNT, START, SOURCES, decode, recordings,
                                             screen, lookup, HERE, gray, crops)


def run(root, work, api, card):
    with (HERE.parent/"game_library/tested.csv").open(encoding="utf8") as f:
        ledger = {r["id"]: r for r in csv.DictReader(f)}
    with pair(work, api, card) as gpus, (work/f"series-{api}-{card}.csv").open(
            "x", newline="", buffering=1) as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow("scene adapter method n start sse l1 nonendpoint eligible dark bright".split())
        for tag, name, _ in SOURCES:
            if tag not in BOXES:
                continue
            print(api, card, tag, flush=True)
            frames = decode(root/name, recordings())
            boxes = screen(frames, tag)
            row = ledger[Path(name).stem]
            for n in range(2, 7):
                for m, gpu in gpus.items():
                    if not np.all(gpu.render(frames[0], frames[0], n) == frames[0]):
                        raise ValueError(("static", tag, n))
                    for i in range(0, COUNT, n):
                        if lookup(row, START+i, START+i+n) != "EXACT":
                            raise ValueError((tag, i, n))
                        a, b = frames[i], frames[i+n]
                        pred = gpu.render(a, b, n, follow=i > 0)
                        if i+n == COUNT and not np.array_equal(pred, gpu.render(a, b, n)):
                            raise ValueError(("independent", tag, n))
                        sse = l1 = nonendpoint = eligible = dark = bright = 0
                        for j, im in enumerate(pred, 1):
                            target = frames[i+j]
                            sse += int(cv2.norm(im, target, cv2.NORM_L2SQR))
                            l1 += int(cv2.norm(im, target, cv2.NORM_L1))
                            nonendpoint += int(not np.array_equal(im, a) and not np.array_equal(im, b))
                        for key, (ref, edge) in boxes.items():
                            seq = ref[i:i+n+1]
                            lo, hi = seq.min(0), seq.max(0)
                            mask = edge & (hi-lo <= 16)
                            y = gray(crops(pred, BOXES[tag][key]))
                            eligible += int(mask.sum())*(n-1)
                            dark += int(((lo-y >= 32) & mask).sum())
                            bright += int(((y-hi >= 32) & mask).sum())
                        w.writerow([tag, card, m, n, START+i, sse, l1, nonendpoint, eligible, dark, bright])
            del frames


if __name__ == "__main__":
    cv2.setNumThreads(2)
    for card in map(int, sys.argv[3:]):
        for api in APIS:
            run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), api, card)
