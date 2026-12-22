"""Replay only registered native UI segments. Cache small RGB crops externally."""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

from experiments.side11.bench import variants, rgba, measure
from .check import START, COUNT, BOXES, SOURCES, decode, recordings, crops

OUTPUTS = ('base', 'loose', 'hold')
METHODS = (*OUTPUTS, 'diag', 'warp')
RATES = (2, 4)


def replay(tag, frames, card, gpus, dest, log):
    boxes = BOXES[tag]
    for n in RATES:
        out = {m: np.empty((n-1, *frames[0].shape), np.uint8) for m in METHODS}
        cache = {(k, m): crops(frames, b) for k, b in boxes.items() for m in METHODS}
        for m in OUTPUTS:
            rgba(gpus[m], frames[0], frames[0], n, out[m])
            if not np.all(out[m] == frames[0]):
                raise ValueError(('identity failed', tag, card, n, m))
        for i in range(0, COUNT, n):
            for m in METHODS:
                rgba(gpus[m], frames[i], frames[i+n], n, out[m])
                for k, box in boxes.items():
                    cache[k, m][i+1:i+n] = crops(out[m], box)
            for slot in range(1, n):
                ref = frames[i+slot]
                # RGBA8 alpha is unchanged. Keep integer sums for exact comparisons.
                row = [tag, card, n, START+i, slot]
                for m in OUTPUTS:
                    im = out[m][slot-1]
                    if cv2.minMaxLoc(cv2.extractChannel(im, 3))[0] != 255:
                        raise ValueError('Unexpected alpha')
                    row.append(int(cv2.norm(ref, im, cv2.NORM_L1)))
                log.writerow(row)
        for (k, m), seq in cache.items():
            np.save(dest/f'{tag}-{k}-{card}-{n}-{m}', seq)
        print(tag, card, n, flush=True)


def run(root, work):
    engines = work/'engines'
    dest = work/'diagnosis'
    dest.mkdir(exist_ok=True)
    ledger = recordings()
    pairs = []
    with (dest/'full.csv').open('w', newline='') as f, \
            variants(engines, 1, METHODS, False) as a, variants(engines, 0, METHODS, False) as b:
        log = csv.writer(f, lineterminator='\n')
        log.writerow(['scene', 'card', 'rate', 'start', 'slot', *OUTPUTS])
        for card, gpus in ((1, a), (0, b)):
            print(card, gpus['base'].adapter, flush=True)
        for tag, name, _ in SOURCES:
            if tag not in BOXES or tag == 'chinese':
                continue
            frames = decode(root/name, ledger)
            pair = work/f'{tag}.rgba'
            np.stack([frames[0], frames[4]]).tofile(pair)
            pairs.append(pair)
            for k, box in BOXES[tag].items():
                np.save(dest/f'{tag}-{k}-ref', crops(frames, box))
            for card, gpus in ((1, a), (0, b)):
                replay(tag, frames, card, gpus, dest, log)
                f.flush()
            del frames
    if len(pairs) != 4:
        raise ValueError('Missing scene')
    for card in (1, 0):
        with variants(engines, card, OUTPUTS, False) as gpus:
            measure(gpus, pairs, 24, dest/f'timing-{card}.csv')


if __name__ == '__main__':
    cv2.setNumThreads(2)
    run(*map(Path, sys.argv[1:]))
