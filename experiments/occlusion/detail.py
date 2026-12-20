"""Stress thin finger silhouettes and narrow gaps on a scrolling texture."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.side11.bench import variants


def fingers(seed, speed, direction):
    rng = np.random.default_rng(seed)
    tex = rng.integers(20, 175, (90, 160, 3), dtype=np.uint8)
    bg = cv2.resize(tex, (640, 360))
    hand = np.zeros(bg.shape[:2], np.uint8)
    cv2.rectangle(hand, (272, 148), (347, 244), 1, -1)
    for x, y, width in ((272, 93, 12), (291, 73, 14), (313, 82, 13), (334, 111, 10)):
        cv2.rectangle(hand, (x, y), (x+width, 148), 1, -1)
        cv2.circle(hand, (x+width//2, y), width//2, 1, -1)
    cv2.line(hand, (279, 198), (245, 150), 1, 16)
    skin = np.clip(rng.normal(0, 6, bg.shape[:2])[..., None] + (220, 155, 107), 0, 255).astype(np.uint8)
    frames, masks = [], []
    for t in range(-2, 3):
        off = (t*2, direction*t*speed)
        fg = np.roll(hand, off, (0, 1))
        left = np.roll(bg, -direction*t*6, axis=1)
        frames.append(np.where(fg[..., None] != 0, np.roll(skin, off, (0, 1)), left))
        tip = np.s_[58+off[0]:150+off[0], 269+off[1]:348+off[1]]
        gate = np.zeros_like(hand, dtype=bool)
        gate[tip] = True
        masks.append((gate & (fg != 0), gate & (fg == 0)))
    return frames, masks


def evaluate(gpus, path):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("seed speed direction method step region pixels abs_rgb".split())
        for seed in (41, 42, 43):
            for speed in (4, 12, 24):
                for direction in (-1, 1):
                    frames, masks = fingers(seed, speed, direction)
                    for name, gpu in gpus.items():
                        outputs = gpu.interpolate_batch(frames[0], frames[-1], 4)
                        for i, out in enumerate(outputs, 1):
                            error = cv2.absdiff(out, frames[i])
                            for tag, mask in zip(("finger", "gap"), masks[i]):
                                writer.writerow((seed, speed, direction, name, i, tag,
                                                 mask.sum(), error[mask].sum()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--names", nargs="+", default=["bias", "smooth", "repair"])
    args = p.parse_args()
    label = f"detail-{args.adapter}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], False) as devices:
        evaluate(devices, args.folder / label)
