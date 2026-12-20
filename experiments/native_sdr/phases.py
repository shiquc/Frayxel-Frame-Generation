"""Check D3D11 phase placement and compare custom vs fixed GPU timings."""
import argparse
import csv
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np

from experiments.flow17.evaluate import pans, position
from experiments.native_sdr.multipliers import read_clip


def check(exe, folder, adapter, writer):
    src, dst = folder/'pan.rgba', folder/'out.rgba'
    frames = next(frames for name, frames in pans(1920) if name == 'pan2/96')
    a, b = [cv2.cvtColor(frame, cv2.COLOR_RGB2RGBA) for frame in (frames[0], frames[-1])]
    np.stack([a, b]).tofile(src)

    def render(times):
        subprocess.run([exe, str(adapter), '1920', '1080', src, '--dump', dst, *map(str, times)],
                       check=True, stdout=subprocess.DEVNULL)
        return np.fromfile(dst, np.uint8).reshape(len(times), *a.shape)

    # Every requested position is an integral translation. Include two
    # adjacent to the endpoints and test a non-midpoint unpaired slot.
    for shifts in ([1, 17, 36, 67, 95], [6, 25, 40, 45], [52, 73, 87], [13, 33], [36]):
        times = [s / 96 for s in shifts]
        batch = render(times)
        for t, s, frame in zip(times, shifts, batch):
            x, score = position(frame, a)
            single = render([t])[0] if len(times) > 1 else frame
            diff = cv2.absdiff(frame, single)
            writer.writerow([adapter, len(times), f'{t:.9f}', s, x, round(score, 6),
                             np.count_nonzero(diff), diff.max()])
            if x != s or score < .9:
                raise ValueError(f"Bad translation at {t}: expected {s}, got {x}, score {score}")


def bench(exe, folder, adapter, writer, pair, rounds):
    h, w = pair.shape[1:3]
    src = folder/'clip.rgba'
    pair.tofile(src)
    cmd = [exe, str(adapter), str(w), str(h), src, str(rounds), '--phases']
    run = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, text=True)
    data = list(csv.DictReader(run.stdout.splitlines()))
    for preset, fast in [('standard', '0'), ('performance', '1')]:
        for rate in range(2, 7):
            results = []
            for mode in ('fixed', 'custom'):
                samples = [r for r in data if r['mode'] == mode and r['fast'] == fast
                           and int(r['multiplier']) == rate]
                if len(samples) != rounds:
                    raise ValueError("Missing samples")
                total = [float(r['total_ms']) for r in samples]
                results.extend([np.median([float(r['fusion_ms']) for r in samples]),
                                *np.percentile(total, [50, 95])])
            delta = (results[4]/results[1]-1)*100
            writer.writerow([adapter, w, preset, rate-1, rounds, *np.round(results, 5), round(delta, 2)])
            print(adapter, w, preset, rate-1, *np.round([results[1], results[4], delta], 3), flush=True)


def compare_fixed(build, baseline, folder, adapter, pair, output):
    """Check the fixed-rate RGBA8 probes against a previous SDK build."""
    h, w = pair.shape[1:3]
    src, dst = folder/'fixed.rgba', folder/'ref.rgba'
    pair.tofile(src)

    def render(root, backend, rate):
        exe = root/'Release'/f'sdr_{backend}.exe'
        subprocess.run([exe, str(adapter), str(w), str(h), 'rgba8', str(rate), src, dst],
                       check=True, stdout=subprocess.DEVNULL)
        return np.fromfile(dst, np.uint8).reshape(rate-1, h, w, 4)

    changed = 0
    with output.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow('backend multiplier changed_bytes max_delta'.split())
        for backend in ('d3d11', 'd3d12', 'vk'):
            for rate in range(2, 7):
                a, b = [render(root, backend, rate) for root in (baseline, build)]
                diff = cv2.absdiff(a.reshape(-1), b.reshape(-1))
                count = np.count_nonzero(diff)
                changed += count
                writer.writerow([backend, rate, count, diff.max()])
    if changed:
        raise ValueError(f'Fixed output changed by {changed} bytes, see {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path, help='external scratch and report directory')
    parser.add_argument('--adapters', type=int, nargs='+', default=[0])
    parser.add_argument('--video', type=Path, help='optional timing source, at least 2560x1440')
    parser.add_argument('--baseline', type=Path, help='check fixed 1080p on the first adapter against this build')
    parser.add_argument('--start', type=int, default=68)
    parser.add_argument('--rounds', type=int, default=32)
    args = parser.parse_args()
    if args.baseline and not args.video:
        parser.error('--baseline requires --video')
    args.output.mkdir(parents=True, exist_ok=True)
    exe = args.build/'Release'/'frayxel_rt_bench.exe'
    cv2.setNumThreads(2)
    with tempfile.TemporaryDirectory(dir=args.output) as tmp:
        folder = Path(tmp)
        with (args.output/'positions.csv').open('w', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow('adapter count phase expected_px measured_px correlation changed_bytes max_diff'.split())
            for adapter in args.adapters:
                check(exe, folder, adapter, writer)
        if not args.video:
            return
        frames = read_clip(args.video, args.start)
        with (args.output/'phases.csv').open('w', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(('adapter width preset count rounds fixed_fusion_ms fixed_p50_ms fixed_p95_ms '
                             'custom_fusion_ms custom_p50_ms custom_p95_ms delta_pct').split())
            for width in (1920, 2560):
                dims = width, width*9//16
                pair = np.stack([cv2.cvtColor(cv2.resize(im[:im.shape[1]*9//16], dims,
                                                        interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2RGBA)
                                 for im in (frames[0], frames[-1])])
                if width == 1920 and args.baseline:
                    compare_fixed(args.build, args.baseline, folder, args.adapters[0],
                                  pair, args.output/'compat.csv')
                for adapter in args.adapters:
                    bench(exe, folder, adapter, writer, pair, args.rounds)
                    f.flush()


if __name__ == '__main__':
    main()
