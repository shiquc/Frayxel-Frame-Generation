"""Exercise the installed Vulkan consumer against a known moving-rail midpoint."""
import argparse
import math
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview import write_png

W, H = 640, 360


def frame(shift):
    pixels = bytearray()
    for y in range(H):
        for x in range(W):
            u = x + .012 * y - shift
            k = round(u / 8)
            d = abs(u - 8*k - .88*math.sin(1.78*k))
            alpha = min(1., max(0., 1.46-d))
            color = 155 + 50*math.cos(2.3*k) + 15*math.sin(.03*y)
            c = int(38 + alpha*(color-38))
            pixels.extend((c, c, c, 255))
    return bytes(pixels)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('consumer', type=Path)
    parser.add_argument('--adapter', type=int, default=0)
    parser.add_argument('--control', action='store_true', help='Measure a build without rail correction')
    args = parser.parse_args()
    pair = Path('rails-input.rgba')
    pair.write_bytes(frame(-3.75) + frame(3.75))
    truth = frame(0)
    frames = []
    for preset in ('standard', 'balanced', 'performance'):
        prefix = 'rail-' + preset
        subprocess.run([str(args.consumer.resolve()), str(W), str(H), preset, str(pair),
                        prefix, str(args.adapter)], check=True)
        for rate in range(2, 7):
            result = Path(f'{prefix}{rate}.rgba')
            if result.stat().st_size != len(truth) * (rate - 1):
                raise ValueError(f'Unexpected size for {result}')
        raw = Path(f'{prefix}2.rgba').read_bytes()
        error = sum(abs(a-b) for a, b in zip(truth[::4], raw[::4])) / (W*H)
        print(f'{preset} 2x MAE = {error:.4f}', flush=True)
        if not args.control and preset != 'performance' and error >= 9:
            raise ValueError(f'Unexpected rail error for {preset}')
        frames.append(raw)
    # The inputs are grayscale. Take a 320x180 center crop, preserving exact pixels.
    scans = bytearray()
    for y in range(90, 270):
        scans.append(0)
        for image in frames + [truth]:
            start = 4 * (y*W + 160)
            row = bytearray(image[start:start+4*320])
            del row[3::4]
            scans.extend(row)
    write_png('rails.png', 4*320, 180, scans)
    print('rails.png: Standard | Balanced | Performance | Reference')


if __name__ == '__main__':
    run()
