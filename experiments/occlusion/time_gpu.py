"""Interleave GPU timestamp queries on fixed inputs with the standard preset."""
import argparse
from pathlib import Path

from experiments.hud.evaluate import timing
from experiments.side11.bench import variants


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--names", nargs="+", default=["bias", "smooth"])
    parser.add_argument("--rounds", type=int, default=32)
    args = parser.parse_args()
    label = f"timing-{args.adapter}-{'-'.join(args.names)}.csv"
    pairs = [args.clips / "frayxel-dev6" / f"{key}.rgba" for key in ("forest", "temple")]
    with variants(args.folder, args.adapter, ["base", *args.names], False) as gpus:
        timing(gpus, args.folder / label, args.rounds, pairs)
