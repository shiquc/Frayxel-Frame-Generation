"""Measure probe coverage and compare the same pixels against the release."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from .diagnose import BOXES, COUNT, START, RATES, OUTPUTS
from .measure import gray

COUNTS = ('eligible protected moved base_dark protected_dark below_floor no_anchor '
          'delta_fail pre_dark moved_dark both_dark pre_moved_dark '
          'loose_dark loose_new hold_dark hold_new base_bright loose_bright hold_bright '
          'base_abs loose_abs hold_abs').split()


def score(src, stem, ref, edges, card, n, pixels):
    key = f'{stem}-{card}-{n}'
    diag = np.load(src/f'{key}-diag.npy')
    data = {m: gray(np.load(src/f'{key}-{m}.npy')) for m in (*OUTPUTS, 'warp')}
    for i in range(0, COUNT, n):
        real = ref[i:i+n+1]
        low, high = real.min(0), real.max(0)
        ok = edges & (high-low <= 16)
        for j in range(i+1, i+n):
            flags, a, b = diag[j].transpose(2, 0, 1)
            if flags.min() < 128:
                raise ValueError(('cut or missing diagnostics', key, j))
            protected = (flags & 3) != 0
            moved = np.maximum(a, b) >= 8
            both = np.minimum(a, b) >= 8
            dark, loose, hold, pre = [ok & (low-v[j] >= 32) for v in data.values()]
            masks = [ok, ok & protected, ok & moved, dark, dark & protected,
                     dark & (flags & 4 == 0), dark & (flags & 8 == 0),
                     dark & (flags & 16 == 0), dark & pre, dark & moved,
                     dark & both, dark & pre & moved,
                     loose, loose & ~dark, hold, hold & ~dark]
            masks.extend(ok & (data[m][j]-high >= 32) for m in OUTPUTS)
            if stem == 'hunter-quest' and n == 2:
                y, x = 18, 219
                pixels.writerow([card, START+j, ref[j,y,x], flags[y,x], a[y,x], b[y,x],
                                 *[v[j,y,x] for v in data.values()]])
            yield [START+i, j-i, *map(np.count_nonzero, masks),
                   *[np.abs(data[m][j]-ref[j])[ok].sum() for m in OUTPUTS]]


def write(src):
    with (src/'slots.csv').open('w', newline='') as f, (src/'totals.csv').open('w', newline='') as g, \
            (src/'pixel.csv').open('w', newline='') as h:
        log, total, pixels = [csv.writer(file, lineterminator='\n') for file in (f, g, h)]
        labels = ['scene', 'region', 'card', 'rate']
        log.writerow([*labels, 'start', 'slot', *COUNTS])
        total.writerow([*labels, *COUNTS])
        pixels.writerow(['card','frame','ref','flags','a_eighths','b_eighths',*OUTPUTS,'warp'])
        for tag, boxes in BOXES.items():
            if tag == 'chinese':
                continue
            for region in boxes:
                stem = f'{tag}-{region}'
                ref = gray(np.load(src/f'{stem}-ref.npy'))
                med = np.median(ref, axis=0).astype(np.float32)
                edges = (med > 100) & (med-cv2.blur(med, (11,11)) >= 20)
                for card in (1, 0):
                    for n in RATES:
                        key = [tag, region, card, n]
                        rows = list(score(src, stem, ref, edges, card, n, pixels))
                        log.writerows([*key, *r] for r in rows)
                        total.writerow([*key, *np.sum(rows, axis=0)[2:]])


if __name__ == '__main__':
    write(Path(sys.argv[1]))
