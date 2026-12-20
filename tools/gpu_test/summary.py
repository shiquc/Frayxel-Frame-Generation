"""Compare complete Frayxel GPU Test v1 logs without combining different devices."""
import argparse
import csv
from itertools import product
from pathlib import Path
import re
from statistics import median
import sys

MODES = ("标准", "性能")
SIZES = ("1920x1080", "2560x1440", "3840x2160")
MOTION = set(product(SIZES, ["运动"], MODES, ["X3", "X4", "X5", "X6"]))
CUT = set(product(SIZES[-1:], ["硬切"], MODES, ["X4", "X6"]))
GPU = re.compile(r"GPU (\d+) / (\d+)\s+(.+?)\s+PCI ([\da-fA-F]+-[\da-fA-F]+)"
                 r"\s+专用显存 \d+ MiB(?:\s+驱动 (\S+))?")


def parse(path):
    lines = path.read_text(encoding="utf-8-sig").strip().splitlines()
    if (len(lines) < 3 or not lines[0].startswith("Frayxel GPU Test v1 | D3D11 V2 | SDR RGBA8")
            or not lines[1].startswith("A 原版 v0.7.5 / B 分块实验 64x32 | 固定合成场景 v1")):
        raise ValueError("需要 v1 分块对照日志")
    cards = []
    active = False
    for line in lines:
        match = GPU.fullmatch(line)
        if match:
            index, count, name, pci, driver = match.groups()
            if active or int(index) != len(cards)+1:
                raise ValueError("显卡顺序异常")
            active, rows, static = True, {}, set()
        elif active and line == f"GPU {index} 通过，全部输出逐字节一致":
            if rows.keys() != MOTION | CUT or static != set(MODES):
                raise ValueError("测试组不完整")
            cards.append((count, name, pci, driver or "-", rows))
            active = False
        elif active and line.startswith("957x483 静止"):
            _, _, mode, frames, check = line.split()
            if mode in static or (frames, check) != ("20", "张逐字节一致"):
                raise ValueError("静止校验异常")
            static.add(mode)
        elif active and line and line[0].isdigit():
            size, scene, mode, rate, _, p50, _, p95, _ = line.split()
            key = size, scene, mode, rate
            if key in rows or not all(re.fullmatch(r"[+-]?\d+\.\d+%", v) for v in (p50, p95)):
                raise ValueError("重复测试组或无效变化率")
            rows[key] = (float(p50[:-1]), float(p95[:-1]))
    n = len(cards)
    footer = f"全部通过 | 显卡 {n} | 失败 0 | 已通过画面 {200*n} | 计时批次 {1344*n} |"
    if active or not n or any(int(c[0]) != n for c in cards) or not lines[-1].startswith(footer):
        raise ValueError("测试失败或报告不完整")
    return cards


def summarize(path, detail=False):
    for _, name, pci, driver, rows in parse(path):
        groups = [("运动", MOTION), ("硬切", CUT)]
        if detail:
            for size, mode in product(SIZES, MODES):
                groups.append((size + " " + mode, {k for k in MOTION if (k[0], k[2]) == (size, mode)}))
        for label, keys in groups:
            p50, p95 = zip(*(rows[k] for k in keys))
            yield (path.stem, name, pci, driver, label, len(keys), sum(v < 0 for v in p50),
                   sum(a < 0 and b < 0 for a, b in zip(p50, p95)),
                   f"{median(p50):+.2f}%", f"{median(p95):+.2f}%")


def spreadsheet_row(row):
    # Reports can come from other machines. Keep names and driver strings as text.
    labels = tuple("'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s
                   for s in row[:4])
    return labels + row[4:]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("inputs", nargs="+", type=Path, help="TXT files or folders containing only reports")
    cli.add_argument("--detail", action="store_true", help="Also group motion by resolution and preset")
    cli.add_argument("--csv", type=Path, help="Save a new UTF-8 CSV")
    args = cli.parse_args()
    paths = sorted({p.resolve() for src in args.inputs
                    for p in (src.glob("*.txt") if src.is_dir() else [src])})
    if not paths:
        cli.error("没有找到报告")
    results = [("报告", "GPU", "PCI", "驱动", "场景", "组数", "P50降低", "两项均降低", "P50变化", "P95变化")]
    for path in paths:
        try:
            results.extend(summarize(path, args.detail))
        except (OSError, ValueError) as exc:
            cli.error(f"{path.name} / {exc}")
    if args.csv:
        try:
            with args.csv.open("x", encoding="utf-8-sig", newline="") as stream:
                csv.writer(stream).writerows(map(spreadsheet_row, results))
        except OSError as exc:
            cli.error(str(exc))
    else:
        csv.writer(sys.stdout, delimiter="\t", lineterminator="\n").writerows(results)


if __name__ == "__main__":
    main()
