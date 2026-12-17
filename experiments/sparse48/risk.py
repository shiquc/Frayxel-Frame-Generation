"""Estimate dev42 midpoint error from the input pair and its baseline output."""
import cv2 as cv
import numpy as np

TILE = 24


def tile_sums(values):
    """Sum each tile, retaining the partial tiles on the right and bottom."""
    h, w = values.shape
    y = np.r_[np.arange(0, h, TILE), h]
    x = np.r_[np.arange(0, w, TILE), w]
    prefix = cv.integral(values, sdepth=cv.CV_64F)
    return np.diff(np.diff(prefix[np.ix_(y, x)], axis=0), axis=1)


def squared(a, b):
    d = cv.absdiff(a, b).astype(np.float32)
    return np.einsum("ijk,ijk->ij", d, d)


def features(a, b, base):
    """Exchange-invariant error proxies and local detail, one row per tile."""
    areas = tile_sums(np.ones(a.shape[:2], np.uint8))
    mean = cv.addWeighted(a, .5, b, .5, 0)
    change = squared(a, b)
    delta = squared(base, mean)
    da, db = squared(a, base), squared(b, base)
    ga, gb, gm = [cv.cvtColor(x, cv.COLOR_RGB2GRAY) for x in (a, b, base)]

    def detail(x):
        return np.abs(cv.Laplacian(x, cv.CV_32F))

    ea, eb, em = map(detail, (ga, gb, gm))
    channels = [change, delta, np.minimum(da, db), np.maximum(da, db),
                np.minimum(ea, eb), np.maximum(ea, eb), em,
                np.abs(ea + eb - 2*em), cv.absdiff(ga, gb),
                (change > 432).astype(np.uint8), (delta > 432).astype(np.uint8)]
    values = [tile_sums(x) / areas for x in channels]
    values.extend(cv.blur(x, (3, 3)) for x in values[:3])
    return np.log1p(np.stack(values, -1)).astype(np.float32), areas


def network(x, model):
    x = (x - model["center"]) / model["scale"]
    for i in range(3):
        x = x @ model[f"w{i}"] + model[f"b{i}"]
        if i < 2:
            x = np.maximum(x, 0)
    return x[..., 0]


def select(scores, fraction):
    if not 0 < fraction <= 1:
        raise ValueError("Expected a tile fraction in (0, 1]")
    count = int(np.ceil(scores.size * fraction))
    return np.argsort(-scores.ravel(), kind="stable")[:count]
