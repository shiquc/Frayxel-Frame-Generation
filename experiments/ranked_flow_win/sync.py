"""Compare the desktop backends on a synthetic 1080p pan with fixed strokes."""
import argparse
import csv
import statistics
import struct
import subprocess
import tempfile
from pathlib import Path


W, H = 1920, 1080


def pixel(mode, t):
    if mode == 'scrgb':
        return struct.pack('<4e', *([0.05 + 8 * (t/255)**2] * 3), 1)
    if mode == 'hdr10':
        return struct.pack('<I', 0xc0000000 | ((280 + 2*t) * 0x100401))
    return bytes((t, t, t, 255))


def frame(mode, shift):
    palette = [pixel(mode, i) for i in range(256)]
    out = bytearray()
    for y in range(H):
        for x in range(W):
            u = x + shift
            t = ((u//9 * 37 + y//13 * 51) ^ (u//37 * 65)) & 255
            out.extend(palette[197 if x % 41 < 2 and y % 57 < 31 else t])
    return out


def errors(mode, result, truth):
    # Grayscale. Sample one pixel per 4x4 cell, with identical offsets across builds.
    stride = 8 if mode == 'scrgb' else 4
    assert len(result) == len(truth) == W * H * stride
    fmt = struct.Struct({'scrgb': '<e', 'hdr10': '<H', 'rgba8': 'B'}[mode])
    total = edge = count = 0
    for y in range(0, H, 4):
        for x in range(0, W, 4):
            i = (y*W + x)*stride
            a, b = fmt.unpack_from(result, i)[0], fmt.unpack_from(truth, i)[0]
            if mode == 'hdr10':
                a, b = a & 1023, b & 1023
            diff = abs(a - b)
            total += diff
            if min(x, y, W-1-x, H-1-y) < 80:
                edge += diff
                count += 1
    return total / (W*H//16), edge / count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('control', 'build', 'scratch', 'csv'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--adapter', type=int, default=0)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch) as tmp, args.csv.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['mode', 'backend', 'build', 'mae', 'border_mae', 'p50_ms', 'p95_ms',
                         *[f'ms_{i}' for i in range(40)]])
        src, dst = Path(tmp)/'pair.bin', Path(tmp)/'mid.bin'
        for mode in ('rgba8', 'scrgb', 'hdr10'):
            src.write_bytes(frame(mode, 0) + frame(mode, 38))
            truth = frame(mode, 19)
            for api in ('d3d11', 'd3d12', 'vk'):
                for name, folder in [('off', args.control), ('on', args.build)]:
                    dst.unlink(missing_ok=True)
                    exe = folder/'Release'/f'sdr_{api}.exe'
                    result = subprocess.check_output([exe.resolve(), str(args.adapter), str(W), str(H), mode,
                                                      '2', src.name, dst.name, '--bench'], cwd=tmp)
                    times = [float(t) for t in result.split()]
                    assert len(times) == 40 and min(times) > 0
                    stats = [*errors(mode, dst.read_bytes(), truth), statistics.median(times),
                             statistics.quantiles(times, n=20, method='inclusive')[-1]]
                    row = [mode, api, name, *[round(x, 6) for x in stats]]
                    print(*row, flush=True)
                    writer.writerow([*row, *times])


if __name__ == '__main__':
    main()
