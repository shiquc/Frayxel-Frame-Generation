"""Train a four-unit side scorer using existing warp and color samples only."""

import argparse
from pathlib import Path

import cv2

from experiments.motion10.visibility import train
from frayxel.gpu import D3D11

# Paired color errors and misses, color separation, change and phase.
COLUMNS = (0, 2, 6, 8, 12, 13, 14)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    with D3D11(args.adapter) as full, D3D11(args.adapter, performance=True, half_flow=True) as half:
        train((full, half), args.folder / "tiny.npz", 160, columns=COLUMNS, width=4)
