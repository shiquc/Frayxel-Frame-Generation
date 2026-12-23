"""Export identical v0.7.5 inputs, outputs and grids into disposable local storage."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_bank.potential import ROOT, endpoints, flow_grid, hd, read_bank, rgba, samples, variants

HERE = Path(__file__).resolve().parent
BANK = HERE.parent/"motion_bank/results"
HELD = {"5","6","11","16","faster-rockets","network-selection"}
TARGET = {"17","2","3","7"}


def split(clip):
    return "hd" if clip in TARGET else "test" if clip in HELD else "train"


def check_split():
    with (ROOT/"experiments/game_library/tested.csv").open(encoding="utf8") as f:
        games = {}
        for r in csv.DictReader(f):
            if not r["scan4_start_last_stride"] and r["id"] not in TARGET:
                continue
            game = r["game"].lower().split("/")[0]
            if games.setdefault(game,split(r["id"])) != split(r["id"]):
                raise ValueError(game)


def run(tmp, bank, dest, card):
    check_split()
    if ROOT in (dest,*dest.parents) or card not in (0,1):
        raise ValueError(dest)
    dest.mkdir(exist_ok=True, parents=True)
    with variants(bank,card,("base","layers"),False) as gpu, (dest/"manifest.csv").open("w",newline="",buffering=1) as file:
        writer = csv.writer(file,lineterminator="\n")
        writer.writerow("split clip start n adapter w h sse".split())
        for group, stream in (("main",samples(tmp/"frayxel-game-library")), ("hd",hd(tmp))):
            with (BANK/group/"quality.csv").open() as f:
                base = {(r["clip"],int(r["start"]),int(r["n"])):int(r["sse"])
                        for r in csv.DictReader(f) if r["adapter"]==str(card) and r["method"]=="base"}
            for clip,start,seq,_ in stream:
                n = len(seq)-1
                if card==0 and (split(clip)=="train" or (group=="hd" and start not in (68,188,240,268,272))):
                    continue
                a,b,out = endpoints(seq)
                rgba(gpu["layers"],a,b,n,out)
                grid = flow_grid(gpu["layers"],a.shape,0)
                extra = read_bank(gpu["layers"],a.shape)
                if not np.isfinite(extra).all() or max(a.shape[:2]) <= 400 or np.max(grid)>=16384:
                    raise ValueError((clip,start))
                rgba(gpu["base"],a,b,n,out)
                official = np.ascontiguousarray(out[...,:3])
                sse = sum(round(cv2.norm(cv2.subtract(x,y,dtype=cv2.CV_16S),cv2.NORM_L2SQR))
                          for x,y in zip(seq[1:-1],official))
                if base[clip,start,n]!=sse:
                    raise ValueError((clip,start,sse))
                np.savez(dest/f"{clip}_{start}_{n}.npz", frames=np.stack(seq), base=official, grid=grid, extra=extra)
                writer.writerow([split(clip),clip,start,n,card,a.shape[1],a.shape[0],sse])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:4]), int(sys.argv[4]))
