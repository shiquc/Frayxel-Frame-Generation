"""Native-scale midpoint inference with overlapping tiles and complementary ramps."""
import numpy as np
from frayxel.core import validate


def spans(length, limit):
    if limit < 64:
        raise ValueError("Expected a tile limit of at least 64")
    if length <= limit:
        return [(0, length, np.ones(length, "f"))]
    count = int(np.ceil((length-limit)/(limit - min(128, limit//4)))) + 1
    starts = np.linspace(0, length-limit, count, dtype=int)
    result = []
    for i, start in enumerate(starts):
        ramp = np.ones(limit, "f")
        if i:
            overlap = int(starts[i-1] + limit - start)
            ramp[:overlap] = (np.arange(overlap) + .5) / overlap
        if i+1 < count:
            overlap = int(start + limit - starts[i+1])
            ramp[-overlap:] = (np.arange(overlap)[::-1] + .5) / overlap
        result.append((int(start), int(start+limit), ramp))
    return result


def tiled(a, b, predict, width=1088, height=640):
    validate(a, b)
    h, w = a.shape[:2]
    total = np.zeros(a.shape, "f")
    coverage = np.zeros((h, w), "f")
    for top, bottom, ry in spans(h, height):
        for left, right, rx in spans(w, width):
            region = np.s_[top:bottom, left:right]
            prediction = predict(a[region], b[region])
            validate(a[region], prediction)
            weight = ry[:, None]*rx[None, :]
            total[region] += prediction * weight[:, :, None]
            coverage[region] += weight
    return np.rint(total / coverage[:, :, None]).clip(0, 255).astype(np.uint8)
