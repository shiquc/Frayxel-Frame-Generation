"""Compare group support rules on the tuning windows and a separate set of clips."""
import argparse
from pathlib import Path

import cv2

from experiments.flow17.evaluate import clips, configure, evaluate, read_windows, variants


def additional(root):
    # No overlap with the frame intervals scored in dev17. The first three
    # games use the same recordings, the last four are separate recordings.
    return read_windows(root, [
        ("skyrim", "frayxel-gameplay-ab-20261213/clips/skyrim.mp4", [296, 312, 424, 440]),
        ("gow", "frayxel-v04-motion-20261213/17.mp4", [48, 54, 78, 84]),
        ("spider", "frayxel-v04-independent-20261213/1.mp4", [24, 42, 80, 208]),
        ("football", "frayxel-v04-motion-20261213/14.mp4", [476, 492]),
        ("stranger", "frayxel-v04-independent-20261213/2.mp4", [32, 160]),
        ("hunter", "frayxel-v04-independent-20261213/3.mp4", [24, 400]),
        ("wwe", "frayxel-v04-independent-20261213/7.mp4", [416, 428]),
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--names", nargs="+", default=["base", "relative", "vote", "strict"])
    parser.add_argument("--set", choices=("original", "additional"), default="additional")
    args = parser.parse_args()
    if args.names[0] != "base":
        parser.error("List base first")
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, args.names, False) as devices:
        configure(devices)
        cases = additional(args.clips) if args.set == "additional" else clips(args.clips)
        out = args.folder / f"{args.set}-{args.adapter}-{'-'.join(args.names)}.csv"
        evaluate(devices, cases, out)
