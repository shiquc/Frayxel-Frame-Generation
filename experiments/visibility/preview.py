"""Generate a local-only, lossless D3D11 comparison using the same GoW frame pair."""
import argparse
import base64
import json
from pathlib import Path

import cv2

from experiments.flow17.evaluate import read_windows
from experiments.side11.bench import variants


def png(frame):
    ok, data = cv2.imencode(".png", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    if not ok:
        raise RuntimeError("PNG encode failed")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def compare(frames, devices):
    outputs = {name: gpu.interpolate_batch(frames[0], frames[-1], 3) for name, gpu in devices.items()}
    outputs["reference"] = frames[1:3]
    result = []
    for title, x, y in (("头部与肩甲", 260, 180), ("右手与地面", 480, 550)):
        roi = (slice(y, y+288), slice(x, x+512))
        for i in range(2):
            result.append(dict(title=f"{title} · 第 {69+i} 帧",
                               images={key: png(value[i][roi]) for key, value in outputs.items()}))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    cv2.setNumThreads(2)
    windows = read_windows(args.clips, [("gow", "frayxel-v04-motion-20261213/17.mp4", [68])])
    try:
        frames = next(group for _, group in windows if len(group) == 4 and group[0].shape[1] == 1920)
    finally:
        windows.close()
    with variants(args.folder, args.adapter, ("base", "fit", "guard"), False) as gpus:
        samples = compare(frames, gpus)
    page = Path(__file__).with_name("preview.html").read_text(encoding="utf8")
    output = args.folder / "comparison.html"
    output.write_text(page.replace("/*SAMPLES*/[]", json.dumps(samples)), encoding="utf8")
    print(output)
