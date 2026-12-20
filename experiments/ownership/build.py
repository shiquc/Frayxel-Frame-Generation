"""Build isolated probes against the v0.7.5 D3D11 shader bundle."""
import argparse
from pathlib import Path

from experiments.direction.build import build

DEFINES = {"compact": "", "full": "#define FULL_SEARCH 1\n", "guard": "#define PRESERVE_SLOW 1\n",
           "support": "#define PRESERVE_SLOW 1\n#define NEIGHBOR_SUPPORT 1\n"}


def source(name):
    return DEFINES[name] + Path(__file__).with_name("recheck.hlsl").read_text(encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("release", type=Path)
    p.add_argument("--names", nargs="+", choices=DEFINES, default=list(DEFINES))
    args = p.parse_args()
    root = Path(__file__).resolve().parents[2]
    work = args.folder.resolve()
    if root in (work, *work.parents):
        raise ValueError("Use an external scratch directory")
    if ((args.release / "midpoint.hlsl").read_text(encoding="utf8") !=
            (root / "frayxel/midpoint.hlsl").read_text(encoding="utf8")):
        raise ValueError("Rebuild the shader bundle and flow probe from this checkout")
    for name in args.names:
        build(work / name, args.release.resolve(), source(name))
