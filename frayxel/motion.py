"""Procedural training triplets with camera motion, moving layers and occlusion."""

import argparse
from pathlib import Path

import cv2
import numpy as np

from .data import write_rgb


def motion_triplet(seed):
    rng = np.random.default_rng(seed)
    w, h = 640, 360
    center = (w / 2, h / 2)

    def texture():
        c = rng.uniform(64, 183, (1, 1, 3))
        image = np.broadcast_to(c, (h, w, 3)).copy().astype(np.float32)
        for pitch, sigma in [(64, 32), (16, 17), (4, 10), (1, 4)]:
            layer = rng.normal(0, sigma, (h // pitch, w // pitch, 3)).astype(np.float32)
            image += cv2.resize(layer, (w, h), interpolation=cv2.INTER_CUBIC)
        image = np.clip(image, 0, 255).astype(np.uint8)
        for i in range(64):
            x, y = map(int, rng.integers([0, 0], [w, h]))
            dx, dy = map(int, rng.integers([4, 4], [80, 80]))
            color = rng.integers(30, 226, 3).tolist()
            cv2.rectangle(image, (x, y), (x + dx, y + dy), color, -1 if i % 3 else 2, cv2.LINE_AA)
        return image

    def layer(offset, zoom, turn, mask=None):
        return texture(), offset, zoom, turn, mask

    travel = rng.normal(0, 1, 2) * rng.uniform(1, 18)
    layers = [layer(travel, rng.uniform(-.025, .025), rng.uniform(-1.5, 1.5))]
    for _ in range(2):
        mask = np.zeros((h, w), np.uint8)
        for i in range(6):
            x, y = map(int, rng.integers([0, 0], [w, h]))
            dx, dy = map(int, rng.integers([20, 16], [125, 115]))
            if i % 2:
                cv2.ellipse(mask, (x, y), (dx // 2, dy // 2), 0, 0, 360, 255, -1)
            else:
                cv2.rectangle(mask, (x, y), (x + dx, y + dy), 255, -1)
        layers.append(layer(travel * rng.uniform(-.5, 1.5) + rng.normal(0, 6, 2),
                            rng.uniform(-.02, .02), rng.uniform(-1, 1), mask))
    if seed % 2:
        mask = np.zeros((h, w), np.uint8)
        for x in range(0, w, int(rng.integers(32, 100))):
            cv2.line(mask, (x, h // 2), (x, h), 255, int(rng.integers(1, 9)))
        layers.append(layer(1.5 * travel, 0, 0, mask))

    def render(t):
        for image, offset, zoom, turn, mask in layers:
            mat = cv2.getRotationMatrix2D(center, turn * t, 1 + zoom * t)
            mat[:, 2] += t * offset
            color = cv2.warpAffine(image, mat, (w, h), borderMode=cv2.BORDER_REFLECT_101)
            if mask is None:
                frame = color
            else:
                alpha = cv2.warpAffine(mask, mat, (w, h))
                frame = cv2.blendLinear(color, frame, alpha.astype('f') / 255,
                                        (255 - alpha).astype('f') / 255)
        frame = cv2.GaussianBlur(frame, (3, 3), .7)
        if seed % 3:
            cv2.drawMarker(frame, (w // 2, h // 2), (255, 255, 255), markerSize=11)
            cv2.putText(frame, 'FX', (16, 32), 0, .8, (255, 255, 255), 1, cv2.LINE_AA)
        return frame

    return tuple(render(t) for t in (-1, 0, 1))


def generate(root, count=144, seed=42):
    """Write training data only. Use a separate set of scenes for validation."""
    root = Path(root)
    if count < 1 or seed < 0:
        raise ValueError("Expected count > 0 and seed >= 0")
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"Choose a new or empty directory: {root}")
    for i in range(count):
        for name, image in zip(("a", "mid", "b"), motion_triplet(seed + i)):
            write_rgb(root / f"{i:05d}" / f"{name}.png", image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--count", type=int, default=144)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    try:
        generate(args.directory, args.count, args.seed)
    except (OSError, ValueError) as error:
        parser.error(str(error))
