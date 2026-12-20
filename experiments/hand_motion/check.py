"""SDR 2x diagnostic. Hold the silhouette fixed, allow whole-hand translation in scoring."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.occlusion.detail import fingers
from experiments.side11.bench import rgba
from frayxel.gpu import D3D11


def scene(scale, seed):
    # Reuse the old rigid silhouette, with a static gray backdrop for segmentation.
    original = fingers(seed, 4, 1)[0][2][56:256, 225:361]
    skin = cv2.resize(original, None, fx=2*scale, fy=2*scale, interpolation=cv2.INTER_NEAREST)
    mask = (skin[..., 0] > 180).astype(np.uint8)
    rng = np.random.default_rng(seed)
    gray = cv2.resize(rng.integers(40, 160, (270, 480), dtype=np.uint8), (1920*scale, 1080*scale))
    bg = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGBA)
    return bg, skin, mask


def pose(bg, skin, mask, axis, pos):
    h, w = mask.shape
    y, x = (bg.shape[0]-h)//2, (bg.shape[1]-w)//2
    x += pos if axis == "x" else 0
    y += pos if axis == "y" else 0
    frame = bg.copy()
    frame[y:y+h, x:x+w, :3] = np.where(mask[..., None], skin, bg[y:y+h, x:x+w, :3])
    return frame, x, y


def measure(actual, mask, x, y, radius):
    # Maximize IoU over integer translations. Count stray silhouettes outside the search too.
    h, w = mask.shape
    search = actual[y-radius:y+h+radius, x-radius:x+w+radius]
    scores = cv2.matchTemplate(search, mask, cv2.TM_CCORR)
    _, _, _, (u, v) = cv2.minMaxLoc(scores)
    expected = int(mask.sum())
    found = cv2.countNonZero(actual)

    def iou(dx, dy):
        pixels = search[dy:dy+h, dx:dx+w]
        hits = cv2.countNonZero(cv2.bitwise_and(pixels, mask))
        return hits / (expected+found-hits)

    return expected, found, iou(radius, radius), iou(u, v), u-radius, v-radius


def silhouette(frame):
    return (cv2.subtract(frame[..., 0], frame[..., 2]) > 56).astype(np.uint8)


def probe(gpu, writer, key, a, b, truth, out, x, y, axis, shift, scale, blur):
    # Constant velocity within one pair. The background stays unchanged, so
    # blurring the composited frame would be wrong. Average the foreground
    # and its coverage separately over the exposure.
    if blur:
        bg, radius = blur
        kernel = (2*radius+1, 1) if axis == "x" else (1, 2*radius+1)

        def expose(frame):
            fg = silhouette(frame)
            color = cv2.blur(cv2.bitwise_and(frame, frame, mask=fg), kernel)
            cover = color[:, :, 3]
            left = cv2.multiply(bg[:, :, 0], 255-cover, scale=1/255)
            return cv2.add(color, cv2.merge([left, left, left, 255-cover]))

        a, b, truth = map(expose, (a, b, truth))
    rgba(gpu, a, b, 2, out)
    actual = silhouette(out[0])
    target = silhouette(truth)
    pad = 40*scale
    x, y = x-pad, y-pad
    mask = target[y:y+480*scale, x:x+352*scale]
    if mask.sum() != target.sum() or not mask.any():
        raise ValueError("Reference clipped")
    # Original mask starts at (225,56). Include the spaces between fingers.
    def error(x0, y0, x1, y1):
        roi = np.s_[y+pad+(y0-56)*2*scale:y+pad+(y1-56)*2*scale,
                    x+pad+(x0-225)*2*scale:x+pad+(x1-225)*2*scale, :3]
        return float(cv2.absdiff(out[0][roi], truth[roi]).mean())

    writer.writerow([*key, shift, int(bool(blur)), *measure(actual, mask, x, y, 96*scale),
                     error(269, 58, 348, 148), error(279, 158, 340, 235)])


def check(gpu, writer, adapter, fast):
    for scale in (1, 2):
        for seed in (41, 42):
            bg, skin, mask = scene(scale, seed)
            out = np.empty((1, *bg.shape), np.uint8)
            for axis in ("x", "y"):
                # Both directions, same positions in reverse on the way back.
                path = np.array([-4, -3, -1, 2, 4, 5, 4, 2, -1, -3, -4])*24*scale
                a, _, _ = pose(bg, skin, mask, axis, int(path[0]))
                for step, (p, q) in enumerate(zip(path, path[1:])):
                    b, _, _ = pose(bg, skin, mask, axis, int(q))
                    truth, x, y = pose(bg, skin, mask, axis, int((p+q)//2))
                    if not np.array_equal(silhouette(truth)[y:y+mask.shape[0], x:x+mask.shape[1]], mask):
                        raise ValueError("Invalid color key")
                    key = adapter, int(fast), bg.shape[1], seed, axis, step
                    probe(gpu, writer, key, a, b, truth, out, x, y, axis, q-p, scale, None)
                    if scale == 2 and abs(q-p) == 96:
                        probe(gpu, writer, key, a, b, truth, out, x, y, axis, q-p, scale, (bg, 24))
                    a = b


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--adapters", type=int, nargs="+", default=[1, 0])
    args = p.parse_args()
    cv2.setNumThreads(2)
    with args.output.open("w", newline="", buffering=1) as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("adapter fast width seed axis step shift blur expected found iou aligned dx dy digits_mae palm_mae".split())
        for adapter in args.adapters:
            for fast in (False, True):
                with D3D11(adapter, performance=fast, half_flow=fast) as gpu:
                    if not gpu.embedded_shaders:
                        raise RuntimeError("Expected the embedded v0.7.5 shader bundle")
                    print(gpu.adapter, fast, flush=True)
                    check(gpu, writer, adapter, fast)
