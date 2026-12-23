"""Run the paired v0.7.5 regression with the same verified windows and metrics."""
from pathlib import Path
import sys

import cv2

from experiments.motion_bank.build import METHODS
from experiments.motion_regions.check import run

if __name__ == "__main__":
    cv2.setNumThreads(2)
    tmp, work = (Path(p).resolve() for p in sys.argv[1:3])
    for group in ("hd", "main"):
        run(tmp, work, work/"data"/group, group, METHODS)
