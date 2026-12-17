"""Two-frame sparse motion correction, with a learned gate for each source."""
import argparse
from pathlib import Path

import cv2 as cv
import numpy as np

from frayxel.core import validate
from frayxel.data import read_rgb, write_rgb
from frayxel.gpu import D3D11
from .motion import coordinates, correspondences, sample, two_fields
from .risk import features, network, select


def gather(image, xy):
    x, y = xy.transpose(2, 0, 1)
    return image[y.clip(0, image.shape[0]-1), x.clip(0, image.shape[1]-1)]


def cell_features(left, right, old, a, b, motion, votes, risk):
    """One feature row for each endpoint of each 4x4 motion proposal."""
    def error(u, v):
        return np.abs(u-v).mean((1, 2))

    def contrast(u):
        return u.std(1).mean(1)

    average = .5 * (a+b)
    diff = np.abs(left-right).mean(2)
    shared = [diff.mean(1), diff.max(1), error(a, b), error(average, old),
              error(.5*(left+right), old), contrast(old), np.linalg.norm(motion, axis=1),
              votes, risk]
    rows = []
    for u, v, x, z in ((left, right, a, b), (right, left, b, a)):
        rows.append(np.stack(shared + [error(u, old), error(v, old), error(u, x), error(u, z),
                                       error(u, average), contrast(u), contrast(v)], axis=1))
    return np.log1p(np.stack(rows, axis=1).clip(0)).astype("f")


def propose(a, b, base, risk_model, fraction=.1, *, by_change=False, matches=None):
    """Select regions and generate four endpoint colors. No midpoint label is read."""
    x, _ = features(a, b, base)
    scores = network(x, risk_model)
    ids = select(x[..., 0] if by_change else scores, fraction)
    centers, xy = coordinates(ids, a.shape[1])
    if matches is None:
        matches = correspondences(a, b)
    fields, support = two_fields(matches, centers)
    old, source, target = [gather(im, xy).astype("f") for im in (base, a, b)]
    limit = np.array(a.shape[1::-1]) - 1
    inside = (xy <= limit).all(2)
    locked = (np.minimum(source, target).min(2) >= 217) & (np.abs(source-target).max(2) < 32)
    risk = scores.ravel()[ids].repeat(36)
    rows, changes, masks = [], [], []
    for layer in range(2):
        motion = fields[:, layer].repeat(36, 0)
        votes = support[:, layer].repeat(36)
        p, q = xy - motion[:, None], xy + motion[:, None]
        left, right = sample(a, p).astype("f"), sample(b, q).astype("f")
        rows.append(cell_features(left, right, old, source, target, motion, votes, risk))
        for color, pos in ((left, p), (right, q)):
            valid = (pos >= 0).all(2) & (pos <= limit).all(2) & inside & ~locked
            valid &= votes[:, None] > .05
            masks.append(valid.any(1))
            changes.append(np.where(valid[..., None], color-old, 0))
    return dict(xy=xy, inside=inside, ids=ids, count=len(matches), fields=fields, support=support,
                old=old, inputs=np.concatenate(rows, 1), valid=np.stack(masks, 1),
                delta=np.stack(changes, 1))


def weights(data, gate, layers=2):
    """Softmax over available endpoints plus a zero-logit baseline."""
    if layers not in (1, 2):
        raise ValueError("Expected one or two motion hypotheses")
    scores = network(data["inputs"], gate)
    valid = data["valid"].copy()
    valid[:, layers*2:] = False
    scores = np.where(valid, scores, -np.inf)
    peak = np.maximum(scores.max(1, keepdims=True), 0)
    numer = np.exp(scores-peak)
    return numer / (np.exp(-peak) + numer.sum(1, keepdims=True))


def compose(base, data, coeff):
    change = np.einsum("nk,nkij->nij", coeff, data["delta"])
    rgb = np.rint(data["old"]+change).clip(0, 255).astype(np.uint8)
    out = base.copy()
    mask = data["inside"]
    x, y = data["xy"][mask].T
    out[y, x] = rgb[mask]
    return out


def interpolate(gpu, a, b, risk, gate, fraction=.1, *, pan=False):
    validate(a, b)
    if np.array_equal(a, b):
        return a.copy()
    base = gpu.interpolate(a, b, flow_only=True)
    matches = correspondences(a, b)
    if pan:
        from .pan import propagate
        result = propagate(a, b, matches)
        if result is not None:
            image, valid = result
            base[valid] = image[valid]
            return base
    data = propose(a, b, base, risk, fraction, matches=matches)
    return compose(base, data, weights(data, gate))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("out")
    parser.add_argument("--fraction", type=float, default=.1)
    parser.add_argument("--pan", action="store_true", help="Enable the separate coherent-translation test")
    args = parser.parse_args()
    cv.setNumThreads(2)
    with D3D11(luma8=True) as ctx, np.load(args.models/"risk.npz") as risk, np.load(args.models/"gate.npz") as gate:
        result = interpolate(ctx, read_rgb(args.a), read_rgb(args.b), dict(risk), dict(gate), args.fraction, pan=args.pan)
        write_rgb(args.out, result)
