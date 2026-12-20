"""Offline diagnostic only. Run separately from timing with the v0.7.5 flow probe."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.history.evaluate import clips, flow_grid
from frayxel.gpu import D3D11


def markers(root, output):
    cv2.setNumThreads(2)
    with output.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("scene adapter width fast cut".split())
        for adapter in (1, 0):
            for fast in (False, True):
                with D3D11(adapter, performance=fast, half_flow=fast) as gpu:
                    for width in (1920, 2560, 3840):
                        for tag, _, frames in clips(root, [6], width, "screen"):
                            scene = tag.split("/")[0]
                            if scene not in ("gow", "spider"):
                                continue
                            gpu.interpolate_batch(frames[0], frames[-1], 2)
                            grid = flow_grid(gpu, frames[0].shape, int(fast))
                            cut = grid[..., 0] >= 16384
                            if np.any(cut) != np.all(cut):
                                raise ValueError("Inconsistent scene cut marker")
                            writer.writerow([scene, adapter, width, int(fast), int(cut.all())])
                            if scene == "spider":
                                break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clips", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    markers(args.clips, args.output)
