"""Check whether suppression removes displaced strokes or damages the moving background."""
import csv
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.side11.bench import rgba, variants


def cases():
    h, w = 540, 960
    mask = np.zeros((h, w), np.uint8)
    cv.putText(mask, '24 / 60', (330, 286), cv.FONT_HERSHEY_SIMPLEX, 2, 255, 3, cv.LINE_AA)
    near = cv.dilate(mask, np.ones((33, 33), np.uint8))
    zones = {'halo': (near > 0) & (mask == 0), 'ink': mask > 0}
    for seed in range(3):
        rng = np.random.default_rng(170 + seed)
        # Textured neutral background with bright details, shared by all opacity levels.
        noise = rng.integers(0, 240, (82, 136), np.uint8)
        bg = cv.resize(noise, (w + 64, h), interpolation=cv.INTER_CUBIC)
        for shift in (24, -64):
            for alpha in (0, 0.65, 1):
                frames = []
                for i in range(5):
                    start = max(0, -shift) + i*shift//4
                    field = bg[:, start:start+w].astype(np.float32)
                    field += (255-field)*(mask*(alpha/255))
                    frames.append(cv.cvtColor(np.rint(field).astype(np.uint8), cv.COLOR_GRAY2RGBA))
                yield seed, shift, alpha, frames, zones


def measure(work, dest, names):
    with variants(work, 1, names, False) as devices, dest.open('w', newline='') as file:
        log = csv.writer(file, lineterminator='\n')
        log.writerow('seed shift alpha method slot zone pixels bright32 dark32 abs_gray'.split())
        for seed, shift, alpha, frames, zones in cases():
            buf = np.empty((3, *frames[0].shape), np.uint8)
            for method, gpu in devices.items():
                rgba(gpu, frames[0], frames[4], 4, buf)
                for slot, frame in enumerate(buf, 1):
                    for zone, mask in zones.items():
                        err = frame[..., 1][mask].astype(np.int16) - frames[slot][..., 1][mask]
                        log.writerow([seed, shift, alpha, method, slot, zone, err.size,
                                      (err >= 32).sum(), (err <= -32).sum(), abs(err).sum()])


if __name__ == '__main__':
    measure(Path(sys.argv[1]), Path(sys.argv[2]), ['base', *sys.argv[3:]])
