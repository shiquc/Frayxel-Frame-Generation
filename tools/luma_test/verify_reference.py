"""Developer check only, for replay on the original two devices and driver versions."""
from pathlib import Path
import csv
import sys

from tools.luma_test.summary import parse, REPLAY

EXP = Path(__file__).resolve().parents[2]/"experiments"


def check(path):
    summary = list(parse(path))
    if len(summary) != 24 or any(row[4] != "OK" for row in summary):
        raise ValueError("Need the complete original machine replay")
    refs = {}
    for api in ("d3d11", "d3d12", "vk"):
        for card in ("0", "1"):
            folder = (EXP/"luma_layers/results/extra" if api == "d3d11"
                      else EXP/"native_luma/results"/f"{api}-{card}")
            with (folder/"quality.csv").open() as f:
                for r in csv.DictReader(f):
                    tag = "clip"+r["clip"]
                    if r["adapter"] == card and tag in REPLAY and r["start"] == "380":
                        refs[api, card, tag, r["n"], r["method"]] = int(r["l1"]), int(r["sse"])
    diffs = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        fields = line.split("\t")
        if fields[0] != "ROW" or fields[3] not in REPLAY:
            continue
        for j, method in enumerate(("base", "two")):
            key = (*fields[1:5], method)
            l1, sse = refs[key]
            if int(fields[11+j]) != l1:
                raise ValueError(("L1", key))
            diffs.append(abs(int(fields[9+j])-sse))
    if len(diffs) != 168:
        raise ValueError(len(diffs))
    print(len(diffs), "matching L1, max SSE difference", max(diffs))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
