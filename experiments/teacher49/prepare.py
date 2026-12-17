"""Build a training cache from authorized RGB triplets and separately predicted teacher PNGs."""
import argparse
from pathlib import Path

import numpy as np

from frayxel.core import validate
from frayxel.data import read_rgb, triplets
from frayxel.gpu import D3D11


def prepare(root, output, gpu):
    output.mkdir(parents=True, exist_ok=False)
    for group in ("games", "maze", "maze120", "synthetic"):
        folder = output / group
        folder.mkdir()
        for i, (key, a, y, b) in enumerate(triplets(root/group)):
            if min(a.shape[:2]) < 64:
                raise ValueError(f"Training sample {group}/{key} is too small for 64x64 crops")
            teacher = read_rgb(root/group/key/"teacher.png")
            validate(a, teacher)
            flow = gpu.interpolate(a, b, flow_only=True)
            np.save(folder/f"{i:03d}.npy", np.stack((a, b, flow, y, teacher)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with D3D11(luma8=True) as gpu:
        prepare(args.root, args.output, gpu)
