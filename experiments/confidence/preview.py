"""Generate the private comparison page from local recordings and diagnostic DLLs."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.evaluate import errors, render, select, signals, tiles
from experiments.confidence.recover import recover
from experiments.confidence.trial import bar
from experiments.coverage.diagnose import flow_grid
from experiments.history.evaluate import clips
from experiments.side11.bench import variants
from experiments.visibility.preview import png


def heat(values, risk):
    ceiling = max(1, np.percentile(values, 99)) if risk else 0.65
    scale = np.clip(values/ceiling, 0, 1)
    if risk:
        scale *= 0.38 + 0.62*select(values)
    palette = np.array([[13, 23, 43], [34, 52, 84], [95, 61, 111],
                        [207, 68, 81], [252, 139, 68], [255, 225, 121]])
    rgb = np.stack([np.interp(scale, np.linspace(0, 1, len(p)), p) for p in palette.T], axis=-1)
    return cv2.resize(rgb.astype(np.uint8), None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)


def compare(gpus, frames, label, rect):
    a, b = frames[0], frames[-1]
    n = len(frames)-1
    base, data = render(gpus, a, b, n)
    gpu = gpus["alternate"].interpolate_batch(a, b, n)
    placed, clean = recover(a, b, flow_grid(gpus["base"], a.shape, 0), base)
    x, y, width, height = rect
    roi = np.s_[y:y+height, x:x+width]
    for j in range(n-1):
        if n == 4 and j != 1:
            continue
        truth = frames[j+1]
        risk = heat(signals(data[j])["color"], True)
        diff = heat(tiles(errors(base[j], truth)[0]), False)
        images = [truth, base[j], gpu[j], placed[j], clean[j], risk, diff, a, b]
        title = label if n == 4 else f"{label} · 第 {69+j} 帧"
        yield dict(title=title, images=[png(im[roi]) for im in images])


def preview(folder, root, adapter):
    if Path(__file__).resolve().parents[2] in (folder, *folder.parents):
        raise ValueError("Keep footage outside the repository")
    cv2.setNumThreads(2)
    samples = []
    with variants(folder, adapter, ["base", "confidence", "alternate"], False) as devices:
        for case, _, frames in clips(root, [3], 1920, "screen"):
            if case == "gow/68":
                samples.extend(compare(devices, frames, "战神 · 人物与武器", (128, 208, 768, 576)))
                break
        samples.extend(compare(devices, bar(), "合成细杆 · 4× 中点", (336, 52, 160, 120)))
    page = Path(__file__).with_name("preview.html").read_text(encoding="utf8")
    (folder / "comparison.html").write_text(page.replace("/*DATA*/[]", json.dumps(samples)), encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    preview(args.folder.resolve(), args.clips, args.adapter)
