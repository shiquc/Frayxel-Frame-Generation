"""Show matched crops, including real frames in the SDK playback sequence."""
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

from .check import START, COUNT


def review(src, ff):
    groups = [('hunter-quest', 'Monster Hunter   /   Quest', 2),
              ('wwe-name', 'WWE 2K24   /   Name', 4),
              ('chinese-alpha65', 'Added text   /   65% opacity', 2),
              ('chinese-white', 'Added text   /   100% opacity', 2)]
    clips = {(s, n): np.load(src/f'{s}-{n}.npy') for s, _, _ in groups
             for n in ('ref', '1-2', '1-4')}

    def panel(n, idx, slow):
        frame = np.full((720, 1280, 3), (16, 21, 28), np.uint8)

        def label(x, y, txt, scale=.6, color=(166, 189, 205)):
            cv2.putText(frame, txt, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)

        label(48, 40, 'RECORDING', .8, (240, 245, 250))
        label(680, 40, f'FRAYXEL   /   STANDARD   {n}x', .8, (85, 226, 197))
        for j, (key, name, scale) in enumerate(groups):
            y = 82+150*j
            label(48, y, name)
            for x, variant in [(48, 'ref'), (680, f'1-{n}')]:
                im = cv2.resize(clips[key, variant][idx], None, fx=scale, fy=scale,
                                interpolation=cv2.INTER_NEAREST)
                h, w = im.shape[:2]
                frame[y+12:y+12+h, x:x+w] = im
        label(48, 696, 'T600   /   D3D11   /   1080p crops')
        label(680, 696, ('1/4 speed' if slow else 'Normal speed') + f'   /   Frame {START+idx}')
        if slow:
            label(1060, 696, 'Generated' if idx % n else 'Input')
        return frame

    with subprocess.Popen([ff, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', '1280x720', '-r', '60000/1001', '-i', '-', '-an', '-c:v',
                           'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p',
                           '-movflags', '+faststart', str(src/'UI-compare.mp4')], stdin=subprocess.PIPE) as proc:
        for n in (2, 4):
            for repeat in (1, 4):
                for idx in range(COUNT):
                    frame = panel(n, idx, repeat == 4)
                    for _ in range(repeat):
                        proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Encoding failed')
    for name, n, i in [('quest', 2, 249), ('text', 4, 227), ('wwe', 4, 290)]:
        rgb = panel(n, i-START, True)
        cv2.imwrite(str(src/f'{name}.png'), rgb[:, :, ::-1])


if __name__ == '__main__':
    review(*map(Path, sys.argv[1:]))
