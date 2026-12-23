"""Local 1:1 crops of measured frames for inspecting improvements and regressions."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_regions.check import ROOT, endpoints, hd, rgba, variants


def export(root, work, dest, method):
    if ROOT in (dest, *dest.parents):
        raise ValueError("Keep game frames outside the repository")
    dest.mkdir(exist_ok=True, parents=True)
    with variants(work, 1, ["base", method], False) as gpus, (dest/(method+".csv")).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("clip start n frame method x y width height base_l1 trial_l1".split())
        for clip, start, seq, _ in hd(root):
            n = len(seq)-1
            if (clip, start, n) not in (("2", 276, 2), ("7", 196, 4)):
                continue
            a, b, out = endpoints(seq)
            pred = []
            for gpu in gpus.values():
                rgba(gpu, a, b, n, out)
                pred.append(np.ascontiguousarray(out[..., :3]))
            # Use the largest signed improvement / regression across the chosen window.
            options = []
            width, height = 240, 144
            for j, ref in enumerate(seq[1:-1]):
                errors = [cv2.absdiff(ref, result[j]).sum(2, dtype=np.int32) for result in pred]
                difference = (errors[0]-errors[1]).astype(np.float32)
                sums = cv2.boxFilter(difference, -1, (width, height), anchor=(0, 0),
                                     normalize=False)[:1081-height, :1921-width]
                if clip == "7":
                    sums = -sums
                y, x = np.unravel_index(sums.argmax(), sums.shape)
                options.append((sums[y, x], j, x, y))
            _, j, x, y = max(options)
            region = np.s_[y:y+height, x:x+width]
            views = [seq[j+1][region], *(im[j][region] for im in pred)]
            tag = f"{clip}-{start+j+1}-{method}.png"
            if not cv2.imwrite(str(dest/tag), cv2.cvtColor(np.hstack(views), cv2.COLOR_RGB2BGR)):
                raise OSError(tag)
            w.writerow([clip, start, n, start+j+1, method, x, y, width, height,
                        *(int(cv2.norm(views[0], im, cv2.NORM_L1)) for im in views[1:])])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    export(*(Path(p).resolve() for p in sys.argv[1:4]), sys.argv[4])
