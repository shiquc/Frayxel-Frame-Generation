"""Score consecutive game sequences using a native SDR probe, without image resizing."""

import argparse
import csv
from itertools import islice
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from frayxel.batch_sequence import COLUMNS, stream, transitions, summarize
from frayxel.sequences import contour_counts, contours


class Native:
    """The file probe is deliberately offline. Its process time is not GPU time."""

    def __init__(self, exe, adapter, work):
        self.exe = exe.resolve(strict=True)
        self.adapter = str(adapter)
        self.work = work

    def interpolate_batch(self, a, b, n):
        h, w = a.shape[:2]
        src, dst = self.work / "input.bin", self.work / "output.bin"
        with src.open("wb") as f:
            for frame in (a, b):
                f.write(cv2.cvtColor(frame, cv2.COLOR_RGB2RGBA).tobytes())
        dst.unlink(missing_ok=True)
        cmd = [self.exe, self.adapter, str(w), str(h), "rgba8", str(n), src.name, dst.name, "--rebind"]
        result = subprocess.run(cmd, cwd=self.work, timeout=90, capture_output=True)
        if result.returncode:
            raise RuntimeError(f"{cmd} failed {result.returncode} {result.stderr!r}")
        rgba = np.fromfile(dst, np.uint8).reshape(n - 1, h, w, 4)
        if np.any(rgba[..., 3] != 255):
            raise ValueError("Non-opaque native frame")
        self.frames = rgba[..., :3].copy()
        return self.frames


def score(probe, shot, name, preview=None, quick=False):
    windows = {n: [] for n in (2, 3, 4)}
    for item in islice(stream(shot), 5 if quick else None):
        for n, window in windows.items():
            window.append(item)
            if len(window) != n + 1:
                continue
            for row in transitions(probe, window):
                start, _, i = row[:3]
                extra = (0, 0, 0)
                if i < n:
                    truth = window[i][1]
                    frame = probe.frames[i-1]
                    extra = contour_counts(frame, contours(truth))
                    if preview and n == 4:
                        target = preview / name / f"{start+i:06d}.png"
                        target.parent.mkdir(exist_ok=True, parents=True)
                        if not cv2.imwrite(str(target), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)):
                            raise OSError(target)
                yield (name, *row, *extra)
            window[:] = [item]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path, help="sdr_d3d12.exe or sdr_vk.exe")
    parser.add_argument("adapter", type=int)
    parser.add_argument("shots", type=Path, help="game/shot/index/{a,mid,b}.png directory")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--preview", type=Path, help="save lossless 4x outputs for local inspection")
    parser.add_argument("--quick", action="store_true", help="only check the first five frames per shot")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    rows = []
    with TemporaryDirectory() as tmp, args.csv.open("w", newline="", encoding="utf8") as out:
        probe = Native(args.exe, args.adapter, Path(tmp))
        writer = csv.writer(out)
        writer.writerow((*COLUMNS, "extra_edges", "missed_edges", "truth_edges"))
        for shot in sorted(p for p in args.shots.glob("*/*") if p.is_dir()):
            name = shot.relative_to(args.shots).as_posix()
            for row in score(probe, shot, name, args.preview, args.quick):
                writer.writerow(row)
                rows.append(row)
            out.flush()
            print(name, len(rows), flush=True)
    if not rows:
        raise ValueError("No complete game windows")
    for result in summarize(rows):
        print(*result)


if __name__ == "__main__":
    main()
