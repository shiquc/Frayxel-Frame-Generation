"""Local lossless comparison, independent of the quantitative evaluation."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from experiments.history.evaluate import clips, configure
from experiments.side11.bench import variants
from experiments.visibility.preview import png


def preview(folder, root):
    samples = []
    with variants(folder, 1, ["base", "history"], False) as devices:
        for name, past, frames in clips(root, [3], 1920, "screen"):
            a, b = frames[0], frames[-1]
            pred = {"base": devices["base"].interpolate_batch(a, b, 3), "reference": frames[1:-1]}
            gpu = devices["history"]
            for mode in (31, 33):
                configure(gpu, mode)
                gpu.interpolate_batch(past, a, 2)
                pred[str(mode)] = gpu.interpolate_next(b, 3)
            if name == "gow/68":
                regions = [("战神 · 头部与肩甲", 260, 180), ("战神 · 右手与地面", 480, 550)]
            else:
                # Show both signs of local change on the same pair. Do not use
                # this choice of crops to compute any aggregate scores.
                def error(key):
                    return sum(cv2.absdiff(im, ref).astype(np.float32).sum(axis=2)
                               for im, ref in zip(pred[key], frames[1:-1]))
                diff = cv2.boxFilter(error("31") - error("base"), -1, (512, 288))
                _, _, better, worse = cv2.minMaxLoc(diff[144:-143, 256:-255])
                regions = [("蜘蛛侠 · 局部误差下降", *better), ("蜘蛛侠 · 局部误差上升", *worse)]
            for title, x, y in regions:
                roi = np.s_[y:y+288, x:x+512]
                for i in range(2):
                    frame = int(name.split("/")[1]) + i + 1
                    samples.append(dict(title=f"{title} · 第 {frame} 帧",
                                        images={k: png(v[i][roi]) for k, v in pred.items()}))
            if name == "spider/36":
                break
    page = Path(__file__).parents[1] / "visibility/preview.html"
    html = page.read_text(encoding="utf8").replace("转镜取色对比", "历史光流对比")
    html = html.replace("快速转镜时的人物轮廓", "历史光流参考 · 局部对照")
    html = html.replace("取自《战神》第 68 和 71 帧之间。", "战神使用固定区域。蜘蛛侠选取方案 31 相对基线误差下降和上升最多的窗口。")
    html = html.replace('base:"默认版",fit:"轨迹修正 · fit",guard:"保留相近色 · guard"',
                        'base:"v0.7.3",m31:"31 · 历史候选",m33:"33 · 五点复查"')
    html = html.replace('value="guard"', 'value="m31"')
    for sample in samples:
        for key in ("31", "33"):
            sample["images"]["m"+key] = sample["images"].pop(key)
    if '/*SAMPLES*/[]' not in html or 'm31:' not in html or len(samples) != 8:
        raise ValueError("Unexpected preview template or missing crops")
    (folder / "comparison.html").write_text(html.replace('/*SAMPLES*/[]', json.dumps(samples)), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    args = parser.parse_args()
    preview(args.folder, args.clips)
