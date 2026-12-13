"""RGB triplet data, including an offline procedural smoke-test dataset."""

from pathlib import Path

import cv2
import numpy as np

from .core import validate
from .model import atomic_write


def read_rgb(path):
    data = Path(path).read_bytes()
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) if data else None
    if image is None or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError(f"Expected an 8-bit color image: {path}")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def write_rgb(path, image):
    if Path(path).suffix.lower() != ".png":
        raise ValueError("Use a .png output path")
    ok, data = cv2.imencode(".png", cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("PNG encoding failed")
    atomic_write(path, data.tobytes())


def triplets(root):
    root = Path(root)
    names = ("a.png", "mid.png", "b.png")
    paths = sorted({p.parent for name in names for p in root.rglob(name)})
    if not paths:
        raise ValueError(f"No triplets in {root}. Expected a.png, mid.png and b.png per folder.")
    for folder in paths:
        a, mid, b = [read_rgb(folder / name) for name in names]
        validate(a, b)
        validate(a, mid)
        yield folder.relative_to(root).as_posix(), a, mid, b


def synthetic(seed):
    """Render three instants independently, including motion boundaries and a fixed HUD."""
    rng = np.random.default_rng(seed)
    w, h = 256, 144
    canvas = rng.integers(10, 225, (32, 48, 3), dtype=np.uint8)
    canvas = cv2.resize(canvas, (w + 96, h + 96), interpolation=cv2.INTER_CUBIC)
    canvas[::20, :] = 240
    canvas[:, ::32] = 25
    dx, dy = rng.integers(-10, 11, 2)
    vx, vy = rng.integers(-15, 16, 2)
    x, y = rng.integers([48, 42], [w - 48, h - 42])
    color = rng.integers(20, 255, 3).tolist()
    for step in (-1, 0, 1):
        u, v = 48 + step * dx, 48 + step * dy
        frame = canvas[v:v + h, u:u + w].copy()
        px, py = int(x + step * vx), int(y + step * vy)
        cv2.rectangle(frame, (px - 30, py - 15), (px + 30, py + 15), color, -1)
        cv2.circle(frame, (px, py), 11, (245, 222, 120), 3, cv2.LINE_AA)
        if seed % 2:
            pole = int(x - step * dx * 2)
            cv2.rectangle(frame, (pole, 0), (pole + 9, h - 1), (24, 52, 84), -1)
        cv2.putText(frame, "FX  60", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, .5,
                    (255, 255, 255), 1, cv2.LINE_AA)
        cv2.drawMarker(frame, (w // 2, h // 2), (255, 255, 255), markerSize=11)
        yield frame


def make_dataset(root, count, seed):
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"Choose a new or empty directory: {root}")
    for i in range(count):
        split = "val" if i % 5 == 0 else "train"
        folder = root / split / f"{i:05d}"
        for name, frame in zip(("a", "mid", "b"), synthetic(seed + i)):
            write_rgb(folder / (name + ".png"), frame)
