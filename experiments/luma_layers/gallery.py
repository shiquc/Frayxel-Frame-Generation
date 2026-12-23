"""Post-hoc diagnostic crops. Columns: recording, default, two, four."""
from pathlib import Path
import csv
import sys

import cv2
import numpy as np

from experiments.luma_layers.check import ROOT, devices, endpoints, hd, rgba
from experiments.ui_flicker.check import SOURCES, recordings, decode, START


def export(dest, card, clip, start, seq, gpus, writer):
    a, b, out = endpoints(seq)
    truth = np.stack(seq[1:-1])
    predictions, scores = {}, {}
    for m, gpu in gpus.items():
        rgba(gpu, a, b, len(seq)-1, out)
        predictions[m] = out[..., :3].copy()
        diff = predictions[m].astype(np.int32)-truth
        scores[m] = (diff*diff).reshape(-1, 9, 120, 10, 192, 3).sum(axis=(2, 4, 5))
    for m in ("two", "four"):
        loss = scores[m]-scores["base"]
        slot, y, x = np.unravel_index(loss.argmax(), loss.shape)
        crop = np.s_[slot, y*120:y*120+120, x*192:x*192+192]
        row = np.hstack([im[crop] for im in (truth, *predictions.values())])
        path = dest/f"{clip}-{start}-{len(seq)-1}-{card}-{m}.png"
        if not cv2.imwrite(str(path), cv2.cvtColor(row, cv2.COLOR_RGB2BGR)):
            raise OSError(path)
        writer.writerow([path.name, start+1+slot, x*192, y*120, *(s[slot,y,x] for s in scores.values())])


def run(root, work, cases):
    dest = work/"gallery"
    if ROOT in (dest, *dest.parents):
        raise ValueError("Use an external directory")
    dest.mkdir(exist_ok=True)
    with (dest/"crops.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("name frame x y base_sse two_sse four_sse".split())
        for card in (1, 0):
            with devices(work, card, ("base", "two", "four")) as gpus:
                for clip, start, seq, _ in hd(root):
                    if (clip, start, len(seq)-1) in (("2",240,2), ("7",200,2), ("3",188,4)):
                        export(dest, card, clip, start, seq, gpus, w)
                for case in cases:
                    tag, start, n = case.split("/")
                    path = next(root/p for t, p, _ in SOURCES if t == tag)
                    i = int(start)-START
                    frames = decode(path, recordings())[i:i+int(n)+1]
                    seq = [cv2.cvtColor(x, cv2.COLOR_RGBA2RGB) for x in frames]
                    export(dest, card, tag, int(start), seq, gpus, w)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:])
