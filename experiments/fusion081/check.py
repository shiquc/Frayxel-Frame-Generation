"""Same-device alternating A/B runs. Both inputs stay on the GPU during timing."""
import argparse
from pathlib import Path
import subprocess

import cv2
import numpy as np

from experiments.history.evaluate import clips


def check(folder, root, rounds):
    if rounds < 16 or rounds % 2:
        raise ValueError("Use an even number of rounds, at least 16")
    if Path(__file__).resolve().parents[2] in (folder, *folder.parents):
        raise ValueError("Use an external scratch directory")
    cv2.setNumThreads(2)
    for width in (1920, 2560, 3840):
        for tag, _, frames in clips(root, [6], width, "screen"):
            scene = tag.split("/")[0]
            if scene not in ("gow", "spider"):
                continue
            pair = np.stack([cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in (frames[0], frames[-1])])
            run(folder, scene, pair, rounds)
            if width == 3840 and scene == "gow":
                cut = pair.copy()
                cut[0] = [0, 0, 0, 255]
                cut[1] = [255, 255, 255, 255]
                run(folder, "cut", cut, rounds)
            if width == 1920 and scene == "gow":
                odd = pair[:, :483, :957].copy()
                run(folder, "odd", odd, 0)
                odd[1] = odd[0]
                run(folder, "still", odd, 0)
                odd[0] = [0, 0, 0, 255]
                odd[1] = [255, 255, 255, 255]
                run(folder, "cut", odd, 0)
            if scene == "spider":
                break


def run(folder, scene, pair, rounds):
    _, h, w, _ = pair.shape
    path = folder / "input.rgba"
    pair.tofile(path)
    for adapter in (1, 0):
        target = folder / f"{scene}-{w}-{adapter}.csv"
        with target.open("w") as output:
            subprocess.run([folder / "pair_probe.exe", str(adapter), str(w), str(h), path, str(rounds)],
                           stdout=output, check=True)
        print(target.name, "passed", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--rounds", type=int, default=40)
    args = p.parse_args()
    check(args.folder.resolve(), args.clips, args.rounds)
