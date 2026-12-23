"""Reproduce the largest relative series regression per device and API."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.native_luma.check import APIS, ROOT, pair
from experiments.native_luma.report import load, METHODS
from experiments.ui_flicker.check import START, SOURCES, decode, recordings


def worst(work, api, card):
    samples = {}
    for r in load(work, f"series-{api}-{card}"):
        k = r["scene"], int(r["n"]), int(r["start"])
        samples.setdefault(k, {})[r["method"]] = int(r["sse"])
    if len(samples) != 696:
        raise ValueError("Incomplete series")
    key = max((k for k in samples if samples[k]["base"]),
              key=lambda k: samples[k]["two"]/samples[k]["base"])
    return (*key, samples[key])


def export(root, work, api, card, writer):
    scene, n, start, check = worst(work, api, card)
    src = next(root/name for tag, name, _ in SOURCES if tag == scene)
    frames = decode(src, recordings())
    i = start-START
    truth = np.stack(frames[i+1:i+n])
    columns = [truth]
    scores = {}
    with pair(work, api, card) as gpus:
        for m in METHODS:
            for j in range(0, i+1, n):
                pred = gpus[m].render(frames[j], frames[j+n], n, follow=j > 0)
            columns.append(pred)
            diff = pred.astype(np.int32)-truth
            scores[m] = (diff*diff).reshape(-1, 9, 120, 10, 192, 4).sum(axis=(2, 4, 5))
            # Match series.py's per-frame OpenCV reduction for the replay check.
            total = sum(int(cv2.norm(im, ref, cv2.NORM_L2SQR)) for im, ref in zip(pred, truth))
            if total != check[m]:
                raise ValueError((api, card, m, "Replay mismatch"))
    loss = scores["two"]-scores["base"]
    k, y, x = np.unravel_index(loss.argmax(), loss.shape)
    panels = np.hstack([col[k, y*120:y*120+120, x*192:x*192+192] for col in columns])
    name = f"{api}-{card}-{scene}-{start}-{n}.png"
    if not cv2.imwrite(str(work/name), cv2.cvtColor(panels, cv2.COLOR_RGBA2BGR)):
        raise OSError(name)
    writer.writerow([name, start+k+1, x*192, y*120, *(scores[m][k,y,x] for m in METHODS)])


if __name__ == "__main__":
    root, work = (Path(s).resolve() for s in sys.argv[1:])
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external directory")
    cv2.setNumThreads(2)
    with (work/"crops.csv").open("x", newline="", buffering=1) as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("name frame x y base_sse two_sse".split())
        for api in APIS:
            for card in (1, 0):
                export(root, work, api, card, writer)
