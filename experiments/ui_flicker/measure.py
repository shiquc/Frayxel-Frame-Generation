"""Count recurring dips that go below every recording sample in a window."""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

from .check import BOXES, RATES, COUNT, START


def gray(images):
    return np.stack([cv2.cvtColor(im, cv2.COLOR_RGB2GRAY) for im in images]).astype(np.int16)


def measure(src, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with (dest/'frames.csv').open('w', newline='') as f, (dest/'summary.csv').open('w', newline='') as s:
        log = csv.writer(f, lineterminator='\n')
        out = csv.writer(s, lineterminator='\n')
        log.writerow('scene region card rate start slot eligible dark bright max_dip'.split())
        out.writerow('scene region card rate eligible dark bright batches affected five_pct locations repeat3 max_repeat worst_frame'.split())
        for scene, boxes in BOXES.items():
            for region in boxes:
                stem = f'{scene}-{region}'
                original = np.load(src/f'{stem}-ref.npy')
                ref = gray(original)
                median = np.median(ref, axis=0).astype(np.float32)
                edges = (median > 100) & (median - cv2.blur(median, (11, 11)) >= 20)
                if scene == 'chinese':
                    edges &= cv2.imread(str(src/'mask.png'), 0) >= 128
                for card in (1, 0):
                    for n in RATES:
                        frames = np.load(src/f'{stem}-{card}-{n}.npy')
                        assert np.array_equal(original[::n], frames[::n])
                        predicted = gray(frames)
                        records, hits, eligible = [], [], []
                        for i in range(0, COUNT, n):
                            real = ref[i:i+n+1]
                            low, high = real.min(0), real.max(0)
                            mask = edges & (high-low <= 16)
                            dips = low-predicted[i+1:i+n]
                            dark = (dips >= 32) & mask
                            bright = (predicted[i+1:i+n]-high >= 32) & mask
                            hits.append(dark.any(0))
                            eligible.append(mask)
                            for j in range(n-1):
                                row = [mask.sum(), dark[j].sum(), bright[j].sum()]
                                records.append([*row, START+i+j+1])
                                log.writerow([scene, region, card, n, START+i, j+1, *row,
                                              dips[j][mask].max(initial=0)])
                        values = np.array(records)
                        counts = np.sum(hits, axis=0)
                        affected = np.sum(hits, axis=(1, 2))
                        totals = np.sum(eligible, axis=(1, 2))
                        out.writerow([scene, region, card, n, *values[:, :3].sum(0),
                                      len(hits), (affected > 0).sum(),
                                      ((totals > 0) & (20*affected >= totals)).sum(),
                                      (counts > 0).sum(), (counts >= 3).sum(), counts.max(),
                                      values[values[:, 1].argmax(), 3] if counts.max() else ''])


if __name__ == '__main__':
    src, dest = map(Path, sys.argv[1:])
    measure(src, dest)
    # Post-hoc example: most recurrent 2x dip on the T600 quest label.
    with (dest/'quest-pixel.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['frame', 'recording', 't600_2x', 'amd_2x'])
        samples = [gray(np.load(src/f'hunter-quest-{k}.npy'))[:, 18, 219]
                   for k in ('ref', '1-2', '0-2')]
        w.writerows(zip(range(START, START+COUNT+1), *samples))
