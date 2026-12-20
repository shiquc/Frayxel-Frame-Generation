"""Distinguish improved and damaged pixels in real clips, with no HUD labels."""
import argparse
import csv
from itertools import chain
from pathlib import Path

import cv2
import numpy as np

from experiments.flow17.evaluate import clips
from experiments.flow18.evaluate import additional
from experiments.hud.evaluate import measure as measure_areas, variants


def overlay(gpus, cases, path):
    # read_windows reuses the input frames between multipliers.
    cross = np.zeros((15, 15), bool)
    cross[7, :] = cross[:, 7] = True
    cross[5:10, 5:10] = False
    text = np.zeros((40, 340), np.uint8)
    cv2.putText(text, "Hold to reload", (4, 28), cv2.FONT_HERSHEY_SIMPLEX,
                0.8, 255, 2, cv2.LINE_AA)
    alpha = text[..., None].astype(np.float32) / 255
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("case width n method step area pixels abs_rgb bad32 changed".split())
        for tag, inputs in cases:
            frames = [f.copy() for f in inputs]
            h, w = frames[0].shape[:2]
            y, x = h//2, w//2
            center = np.s_[y-7:y+8, x-7:x+8]
            bottom = np.s_[h-140:h-100, x-170:x+170]
            # Include displaced copies of the glyphs, not only errors on the ink.
            margin = np.s_[h-172:h-68, x-234:x+234]
            for frame in frames:
                frame[center][cross] = (0, 255, 0)
                frame[bottom] = np.rint(frame[bottom]*(1-alpha) + alpha*(255, 207, 20))
            areas = {"cross": (center, cross), "subtitle": (bottom, text > 0),
                     "text_core": (bottom, text == 255), "text_edge": (bottom, (text > 0) & (text < 255)),
                     "text_surround": (margin, np.pad(text == 0, ((32, 32), (64, 64)), constant_values=True)),
                     "halo": (center, ~cross)}
            measure_areas(gpus, frames, areas, writer, (tag, w))


def measure(gpus, cases, path):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("case width n step method changed better worse base_abs new_abs severe".split())
        for tag, frames in cases:
            n = len(frames)-1
            for name, gpu in gpus.items():
                result = gpu.interpolate_batch(frames[0], frames[-1], n)
                if name == "base":
                    base = result
                    continue
                for i, frame in enumerate(result):
                    # Only count pixels affected by the shader change. Full-frame
                    # averages can conceal a broken reticle or small glyph.
                    mask = cv2.inRange(cv2.absdiff(frame, base[i]), (0, 0, 0), (0, 0, 0)) == 0
                    truth = frames[i+1][mask].astype(np.int16)
                    old = np.abs(base[i][mask]-truth).sum(axis=1)
                    new = np.abs(frame[mask]-truth).sum(axis=1)
                    writer.writerow((tag, frame.shape[1], n, i+1, name, len(old),
                                     (new < old).sum(), (new > old).sum(), old.sum(), new.sum(),
                                     (new > old + 96).sum()))
            stream.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--names", nargs="+", default=["sdk"])
    parser.add_argument("--overlay", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(2)
    mode = "fast" if args.fast else "standard"
    label = "overlay" if args.overlay else "game"
    path = args.folder / f"{label}-{args.adapter}-{mode}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], args.fast) as gpus:
        score = overlay if args.overlay else measure
        score(gpus, chain(clips(args.clips), additional(args.clips)), path)
