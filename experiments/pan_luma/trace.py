"""Extract the causal coarse cell, with a check against the portable readback hashes."""
import csv
from pathlib import Path
import sys
import numpy as np

from experiments.pan_luma.build import HERE
from experiments.pan_luma.real import load


def run(work,detail,split,fused):
    with (work/"cell.csv").open("x",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow("card run pass x y x1 y1 x2 y2".split())
        report=HERE.parent/"native_luma/reports/Frayxel-Luma-20261223-200846-99f8e834.txt"
        lines=[a.split("\t") for a in report.read_text(encoding="utf-8-sig").splitlines()]
        for card in (1,0):
            ref,two=[np.load(work/f"initial-{card}-{m}-5.npy") for m in ("ref","two")]
            y,x=np.argwhere(np.any(ref!=two,axis=2)).reshape(2)
            assert (x,y)==(3,1)
            row=next(r for r in lines if r[0:5]==["ROW","d3d11",str(card),"pan","4"])
            initial=load(work/f"initial-{card}.csv")
            for name,digest in zip(("ref","two"),row[-2:]):
                assert all(r["sha256"]==digest for r in initial if r["method"] in (name,name+"_local"))
            for folder,tag in ((work,"initial"),(work,"diag"),(work,"match"),
                               (detail,"verify"),(split,"split"),(fused,"fused")):
                for p in sorted(folder.glob(f"{tag}-{card}-*-5.npy")):
                    m=p.name.split("-")[2]
                    writer.writerow([card,tag,m,x,y,*(np.load(p)[y,x]/32)])


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
