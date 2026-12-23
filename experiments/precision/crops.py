"""Export two post-hoc regression crops using the project's readback tool."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_regions import check
from experiments.precision.build import ROOT


def crops(root, work, dest):
    if ROOT in (dest, *dest.parents):
        raise ValueError("Save images outside the repository")
    dest.mkdir(parents=True, exist_ok=True)
    targets = {("2", 240, 2): "mixed", ("3", 272, 4): "u8"}
    with check.variants(work, 1, ("base", "mixed", "u8"), False) as gpus:
        for name, mode in (("mixed", 2), ("u8", 1)):
            g = gpus[name]
            if g.lib.fxSetLumaMode(g.handle, mode):
                raise RuntimeError(g.lib.fxLastError())
        for clip, start, seq, _ in check.hd(root):
            key = (clip, start, len(seq)-1)
            if key not in targets:
                continue
            a, b, out = check.endpoints(seq)
            losses = []
            for method in ("base", targets[key]):
                check.rgba(gpus[method], a, b, key[-1], out)
                err = out[..., :3].astype(np.int32) - np.stack(seq[1:-1])
                losses.append((err*err).reshape(-1, 9, 120, 10, 192, 3).sum(axis=(2, 4, 5)))
            delta = losses[1]-losses[0]
            slot, y, x = np.unravel_index(delta.argmax(), delta.shape)
            print(targets[key], start+1+slot, 192*x, 120*y, delta.max())
            check.FOCUS[key] = {targets[key]: (192*x, 120*y, 192, 120)}
            with (dest/(targets[key]+".csv")).open("w", newline="") as f:
                check.measure(clip, start, seq, False, 1, gpus,
                              {"quality": csv.writer(f), "regions": csv.writer(f)}, dest, {})


if __name__ == "__main__":
    cv2.setNumThreads(2)
    crops(*(Path(s).resolve() for s in sys.argv[1:]))
