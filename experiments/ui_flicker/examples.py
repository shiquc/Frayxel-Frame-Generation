"""Export matched examples outside the repo. All regions are chosen after scoring."""
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

from .diagnose import START, OUTPUTS, SOURCES, decode, recordings, rgba, variants

LABELS = ('Recording', 'v0.7.5', '2   Loose HUD', '3   Hold still')


def label(image, x, y, text):
    cv2.putText(image, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, .68,
                (230, 236, 241), 1, cv2.LINE_AA)


def save(path, panel):
    if not cv2.imwrite(str(path), panel[:, :, ::-1]):
        raise IOError(path)


def panel(clips, n, quest, name_frame, mode=''):
    panel = np.full((438, 1410, 3), (17, 24, 34), np.uint8)
    label(panel, 18, 36, mode)
    label(panel, 195, 36, f'Monster Hunter World   /   #{quest}   /   {n}x')
    label(panel, 938, 36, f'WWE 2K24   /   #{name_frame}   /   {n}x')
    for i, name in enumerate(('ref', *OUTPUTS)):
        y = 62+92*i
        label(panel, 18, y+46, LABELS[i])
        for x, tag, index, scale in [(195,'hunter-quest',quest,3), (938,'wwe-name',name_frame,4)]:
            im = clips[tag, name][index-START]
            crop = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
            h, w = crop.shape[:2]
            panel[y:y+h,x:x+w] = crop
    return panel


def ui(work, ff):
    with subprocess.Popen([ff, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', '1410x438', '-r', '60000/1001', '-i', '-', '-an', '-c:v',
                           'libx264', '-preset', 'veryfast', '-crf', '11', '-pix_fmt', 'yuv420p',
                           '-movflags', '+faststart', str(work/'UI-probes.mp4')], stdin=subprocess.PIPE) as proc:
        for n in (2, 4):
            clips = {}
            for tag in ('hunter-quest', 'wwe-name'):
                for name in ('ref', *OUTPUTS):
                    suffix = 'ref' if name == 'ref' else f'1-{n}-{name}'
                    clips[tag, name] = np.load(work/'diagnosis'/f'{tag}-{suffix}.npy')
            if n == 4:
                save(work/'UI-probes.png', panel(clips, n, 181, 290))
            for repeat, mode in [(1,'Normal'), (4,'1/4 speed')]:
                for j in range(START, START+120):
                    pixels = panel(clips, n, j, j, mode).tobytes()
                    for _ in range(repeat):
                        proc.stdin.write(pixels)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Encoding failed')


def regression(root, work):
    # A high-error 2x example for BOTH changes. Find the largest shared loss
    # in a 192x96 window, using the same coordinates for all four crops.
    frames = decode(root/next(name for tag, name, _ in SOURCES if tag == 'gow'), recordings())
    i = 206-START
    images = [frames[i+1]]
    with variants(work/'engines', 1, OUTPUTS, False) as gpus:
        for m in OUTPUTS:
            out = np.empty((1, *frames[0].shape), np.uint8)
            rgba(gpus[m], frames[i], frames[i+2], 2, out)
            images.append(out[0])
    errors = [cv2.absdiff(im,images[0]).sum(2).astype(np.float32) for im in images[1:]]
    damage = np.minimum(*[cv2.blur(err-errors[0], (192,96)) for err in errors[1:]])
    y,x = np.unravel_index(damage[48:-48,96:-96].argmax(), damage[48:-48,96:-96].shape)
    panel = np.full((736, 1212, 3), (17, 24, 34), np.uint8)
    label(panel, 20, 33, f'God of War   /   #207   /   2x   /   crop ({x}, {y})')
    for j, im in enumerate(images):
        u,v = 20+(j%2)*596, 88+(j//2)*340
        label(panel,u,v-13,LABELS[j])
        panel[v:v+288,u:u+576] = cv2.resize(im[y:y+96,x:x+192,:3], (576,288),
                                             interpolation=cv2.INTER_NEAREST)
    save(work/'UI-regression.png', panel)


if __name__ == '__main__':
    root, work, ff = map(Path, sys.argv[1:])
    ui(work, ff)
    regression(root, work)
