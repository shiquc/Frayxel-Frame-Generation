"""Optional local-only lossless test inputs from the registered 1080p windows."""
from pathlib import Path
import gzip
import sys
import cv2
from experiments.luma_layers.check import extra
from tools.luma_test.build import ROOT


def export(root, work):
    if ROOT in (work, *work.parents):
        raise ValueError("Keep private samples outside the repository")
    dest = work/"samples"
    dest.mkdir()
    for clip, start, frames, _ in extra(root):
        if start != 380 or len(frames) != 5 or frames[0].shape != (1080, 1920, 3):
            continue
        with gzip.open(dest/f"clip{clip}.gz", "wb", compresslevel=1) as f:
            for im in frames:
                f.write(cv2.cvtColor(im, cv2.COLOR_RGB2RGBA).tobytes())
    if len(list(dest.glob("clip*.gz"))) != 7:
        raise ValueError("Expected seven inputs")


if __name__ == "__main__":
    export(*(Path(p).resolve() for p in sys.argv[1:]))
