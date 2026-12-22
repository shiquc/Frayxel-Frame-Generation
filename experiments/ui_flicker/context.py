"""Hold the exterior at either endpoint. Leave all samples inside the box intact."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from .diagnose import (BOXES, COUNT, START, RATES, SOURCES, decode, recordings,
                       crops, variants, rgba)
from .measure import gray


def count(frames, tag, region, card, gpu, src, log):
    box = BOXES[tag][region]
    x, y, w, h = box
    ref = gray(crops(frames, box))
    med = np.median(ref, axis=0).astype(np.float32)
    edges = (med > 100) & (med-cv2.blur(med, (11,11)) >= 20)
    for n in RATES:
        out = np.empty((n-1, *frames[0].shape), np.uint8)
        base = gray(np.load(src/f'{tag}-{region}-{card}-{n}-base.npy'))
        for i in range(0, COUNT, n):
            a, b = frames[i], frames[i+n]
            real = ref[i:i+n+1]
            low = real.min(0)
            high = real.max(0)
            ok = edges & (high-low <= 16)
            before = (low-base[i+1:i+n] >= 32) & ok
            for pad in (4, 16):
                keep = np.s_[y-pad:y+h+pad,x-pad:x+w+pad]
                for side in ('A', 'B'):
                    # Only replace pixels OUTSIDE keep in one of the endpoints.
                    fixed = a.copy() if side == 'A' else b.copy()
                    fixed[keep] = b[keep] if side == 'A' else a[keep]
                    left, right = (a, fixed) if side == 'A' else (fixed, b)
                    rgba(gpu, left, right, n, out)
                    pred = gray(crops(out, box))
                    after = (low-pred >= 32) & ok
                    log.writerow([tag, region, card, n, START+i, pad, side,
                                  before.sum(), after.sum(), (after & ~before).sum(),
                                  ((pred-high >= 32) & ok).sum()])


def run(root, work):
    src = work/'diagnosis'
    ledger = recordings()
    with (src/'context.csv').open('w', newline='') as f, \
            variants(work/'engines', 1, ['base'], False) as a, \
            variants(work/'engines', 0, ['base'], False) as b:
        log = csv.writer(f, lineterminator='\n')
        log.writerow('scene region card rate start margin outside base_dark dark new bright'.split())
        for tag, name, _ in SOURCES:
            if tag not in ('hunter', 'wwe'):
                continue
            region = 'quest' if tag == 'hunter' else 'name'
            frames = decode(root/name, ledger)
            for card, gpu in ((1, a['base']), (0, b['base'])):
                count(frames, tag, region, card, gpu, src, log)
                print(tag, card, flush=True)
                f.flush()
            del frames


if __name__ == '__main__':
    cv2.setNumThreads(2)
    run(*map(Path, sys.argv[1:]))
