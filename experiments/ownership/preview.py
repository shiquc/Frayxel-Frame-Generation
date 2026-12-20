"""Render both held-out frames and a regression crop in a private comparison page."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from experiments.direction.validate import devices
from experiments.flow17.evaluate import read_windows
from experiments.history.evaluate import SOURCES
from experiments.ownership.inspect_grid import MODES
from experiments.visibility.preview import png


def regression_crop(reference, base, trial):
    # Fixed-size crop with the largest increase in pooled squared RGB error.
    def difference(seq):
        return sum(np.square(cv2.absdiff(a, b).astype(np.float32)).sum(axis=2)
                   for a, b in zip(seq, reference))
    delta = difference(trial) - difference(base)
    pooled = cv2.boxFilter(delta, cv2.CV_64F, (512, 288))
    _, peak, _, location = cv2.minMaxLoc(pooled[144:-143, 256:-255])
    if peak <= 0:
        raise ValueError("No local regression for this adapter and candidate")
    return location


def preview(folder, root, adapter):
    if Path(__file__).resolve().parents[2] in (folder, *folder.parents):
        raise ValueError("Use a scratch directory outside the repository")
    samples = []
    with devices(folder, adapter, MODES) as gpus:
        starts = {"gow": [68], "skyrim": [312]}
        sources = [(name, path, starts[name]) for name, path, _ in SOURCES if name in starts]
        for tag, frames in read_windows(root, sources):
            if len(frames) != 4 or frames[0].shape[1] != 1920:
                continue
            pred = {f"m{mode}": gpu.interpolate_batch(frames[0], frames[-1], 3)
                    for mode, gpu in gpus.items()}
            pred["reference"] = frames[1:-1]
            if tag == "gow/68":
                regions = [("战神 · 头部", 245, 176), ("战神 · 肩甲与斧刃", 231, 377)]
            else:
                regions = [("上古卷轴 · 31 退步局部",
                            *regression_crop(frames[1:-1], pred["m0"], pred["m31"]))]
            for title, x, y in regions:
                for i in range(2):
                    frame = int(tag.split("/")[1]) + i + 1
                    samples.append(dict(title=f"{title} · 第 {frame} 帧",
                                        images={k: png(v[i][y:y+288, x:x+512]) for k, v in pred.items()}))
            if tag == "skyrim/312":
                break
    page = (Path(__file__).parents[1]/"visibility/preview.html").read_text(encoding="utf8")
    page = page.replace("转镜取色对比", "运动复查对比").replace(
        "取自《战神》第 68 和 71 帧之间。", "战神使用两个固定区域，上古卷轴选取方案 31 平方误差增幅最大的局部。")
    page = page.replace('base:"默认版",fit:"轨迹修正 · fit",guard:"保留相近色 · guard"',
                        'm0:"v0.7.5",m31:"31 · 稀疏搜索",m32:"32 · 密集搜索",m33:"33 · 反向候选"')
    page = page.replace('el("b").value="guard"', 'el("b").value="m31"')
    if len(samples) != 6 or "/*SAMPLES*/[]" not in page or "m31:" not in page:
        raise ValueError("Unexpected preview template or missing samples")
    (folder / "comparison.html").write_text(page.replace("/*SAMPLES*/[]", json.dumps(samples)),
                                             encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    cv2.setNumThreads(2)
    preview(args.folder.resolve(), args.clips, args.adapter)
