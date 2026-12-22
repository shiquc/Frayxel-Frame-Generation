"""Measure repeated darkening of fixed strokes in native v0.7.5 SDR output."""
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from experiments.history.evaluate import SOURCES
from experiments.side11.bench import variants, rgba

START = 180
COUNT = 120
RATES = (2, 3, 4, 5, 6)
# Fixed screen boxes selected on the recording, before running interpolation.
BOXES = {
    'hunter': {'quest': (1556, 149, 240, 26), 'title': (1620, 110, 148, 28)},
    'stranger': {'lock': (675, 786, 128, 36), 'jack': (128, 922, 54, 30),
                 'skill': (474, 1022, 130, 36)},
    'gow': {'hp': (254, 938, 340, 20), 'buttons': (290, 985, 96, 44)},
    'wwe': {'name': (110, 946, 112, 18), 'hp': (118, 970, 216, 20)},
    'chinese': {'white': (720, 380, 272, 48), 'alpha65': (720, 380, 272, 48)},
}


def crops(seq, box):
    x, y, w, h = box
    return np.stack([im[y:y+h, x:x+w, :3] for im in seq])


def render_text(ff):
    # Render a coverage mask once. No UI labels or masks reach the SDK.
    filt = r"drawtext=fontfile='C\:/Windows/Fonts/msyh.ttc':text='任务目标  前往营地':fontsize=26:x=8:y=9:fontcolor=white"
    pixels = subprocess.check_output([ff, '-v', 'error', '-f', 'lavfi', '-i',
        'color=black:s=272x48', '-vf', filt, '-frames:v', '1', '-pix_fmt', 'gray',
        '-f', 'rawvideo', '-'])
    mask = np.frombuffer(pixels, np.uint8).reshape(48, 272)
    if np.count_nonzero(mask) < 500:
        raise ValueError('Missing glyphs')
    return mask


def add_text(frames, mask, opacity):
    x, y, w, h = BOXES['chinese']['white']
    ink = mask[:, :, None].astype(np.float32) / 255
    border = cv2.dilate(mask, np.ones((3, 3), np.uint8))[:, :, None] / 255
    for frame in frames:
        region = frame[y:y+h, x:x+w, :3]
        region[:] = np.rint(region * (1-opacity*border) + 255*opacity*ink)


def record(gpu, frames, boxes, dest, tag, card):
    if len(frames) != COUNT+1:
        raise ValueError('Incomplete segment')
    for rate in RATES:
        out = np.empty((rate-1, *frames[0].shape), np.uint8)
        data = {name: crops(frames, box) for name, box in boxes.items()}
        rgba(gpu, frames[0], frames[0], rate, out)
        if not np.all(out == frames[0]):
            raise ValueError(('static frame changed', tag, rate, card))
        for i in range(0, COUNT, rate):
            rgba(gpu, frames[i], frames[i+rate], rate, out)
            for name, box in boxes.items():
                data[name][i+1:i+rate] = crops(out, box)
        for name, result in data.items():
            prefix = dest / f'{tag}-{name}-{card}-{rate}'
            np.save(prefix, result)
            if card == 1 and rate == 2:
                np.save(dest / f'{tag}-{name}-ref', crops(frames, boxes[name]))


def recordings():
    with (Path(__file__).parents[1]/'game_library/tested.csv').open(encoding='utf8') as f:
        ledger = {r['sha256']: r['id'] for r in csv.DictReader(f)}
    return ledger


def decode(path, ledger):
    if ledger[hashlib.sha256(path.read_bytes()).hexdigest()] != path.stem:
        raise ValueError(path)
    cap = cv2.VideoCapture(str(path))
    for i in range(START):
        if not cap.grab():
            raise EOFError(i)
    frames = []
    for i in range(COUNT+1):
        ok, im = cap.read()
        if not ok:
            raise EOFError(i)
        im = im[:im.shape[1]*9//16]
        im = cv2.resize(im, (1920, 1080), interpolation=cv2.INTER_AREA)
        frames.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGBA))
    cap.release()
    return frames


def generate(root, engines, dest, ff):
    dest.mkdir(exist_ok=True, parents=True)
    ledger = recordings()
    mask = render_text(ff)
    cv2.imwrite(str(dest/'mask.png'), mask)
    with variants(engines, 1, ['base'], False) as a, variants(engines, 0, ['base'], False) as b:
        cards = [(1, a['base']), (0, b['base'])]
        for card, gpu in cards:
            print(card, gpu.adapter, flush=True)
        for tag, name, _ in SOURCES:
            if tag not in BOXES:
                continue
            frames = decode(root/name, ledger)
            for card, gpu in cards:
                print(tag, card, flush=True)
                record(gpu, frames, BOXES[tag], dest, tag, card)
            if tag == 'hunter':
                old = crops(frames, BOXES['chinese']['white'])
                for label, opacity in [('white', 1), ('alpha65', .65)]:
                    print(label, flush=True)
                    for frame, orig in zip(frames, old):
                        frame[380:428, 720:992, :3] = orig
                    add_text(frames, mask, opacity)
                    for card, gpu in cards:
                        record(gpu, frames, {label: BOXES['chinese'][label]}, dest, 'chinese', card)
            del frames


if __name__ == '__main__':
    cv2.setNumThreads(2)
    generate(*[Path(p).resolve() for p in sys.argv[1:]])
