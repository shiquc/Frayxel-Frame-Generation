"""Offline, per-trajectory decision shared by the three 4x output phases."""

import io

import numpy as np

from experiments.motion9.evaluate import projections
from experiments.motion9.model import grid_points, predict
from frayxel.model import atomic_write
from frayxel.train import adam

EARLY = 14
FULL = EARLY + 6


def candidates(a, b, field, step, motion):
    pairs, features = grid_points(a, b, field, step)
    confidence, residual = predict(motion, features)
    valid = confidence >= .95
    pairs, residual = pairs[valid], residual[valid]
    left, right = pairs[:, :2], pairs[:, 2:]
    x, y = (left//step).T
    delta = right-left
    # Disagreement with adjacent cells indicates a possible motion boundary.
    neighbors = []
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        u, v = (x+dx).clip(0, field.shape[1]-1), (y+dy).clip(0, field.shape[0]-1)
        neighbors.append(np.max(abs(field[v, u, :2]-delta), axis=1))
    context = np.column_stack((features[valid, :6], abs(residual), abs(delta)/32,
                               np.min(neighbors, axis=0)/step, np.max(neighbors, axis=0)/step,
                               (1-confidence[valid])*20, np.full(len(pairs), step/8)))
    return pairs, residual, context.clip(0, 5).astype(np.float32)


def preview(a, b, base, pairs, residual, context):
    # Resolve collisions before gating, so rejecting a trajectory cannot expose a
    # previously suppressed competitor. This makes individual savings additive.
    edits = list(projections(a, b, pairs, residual))
    count = len(pairs)
    extra = np.zeros((count, 6), np.float32)
    for t, loc, color, owner in edits:
        before = base[t].reshape(-1, 3)[loc].astype(np.int16)
        difference = np.mean(abs(before-color), axis=1)
        extra[:, t] = np.bincount(owner, minlength=count)/25
        extra[:, 3+t] = np.bincount(owner, difference, minlength=count)/(25*32)
    return edits, np.column_stack((context, extra))


def savings(base, refs, edits, count):
    """Signed RGB SSE saved across all three phases. Training / scoring only."""
    gains = np.zeros(count, np.int64)
    for t, loc, color, owner in edits:
        truth = refs[t].reshape(-1, 3)[loc].astype(np.int32)
        before = base[t].reshape(-1, 3)[loc]
        diff = ((before-truth)**2 - (color-truth)**2).sum(axis=1)
        np.add.at(gains, owner, diff)
    return gains


def compose(base, edits, keep):
    if not np.any(keep):
        return base
    result = base.copy()
    for t, loc, color, owner in edits:
        take = keep[owner]
        result[t].reshape(-1, 3)[loc[take]] = color[take]
    return result


def fit(x, gains, steps=1400, *, width=12):
    """Learn the sign of the gain with larger penalties for costly decisions."""
    valid = gains != 0
    x, gains = x[valid], gains[valid]
    if not len(gains):
        raise ValueError("No nonzero training gains")
    labels = (gains > 0).astype(np.float32)
    weight = np.minimum(abs(gains), np.percentile(abs(gains), 99)).astype(np.float32)
    weight /= weight.mean()
    rng = np.random.default_rng(1010)
    model = dict(w=rng.normal(0, .3, (x.shape[1], width)).astype(np.float32),
                 b=np.zeros(width, np.float32), out=rng.normal(0, .25, width).astype(np.float32),
                 bias=np.zeros(1, np.float32))
    first, second = [{k: np.zeros_like(v) for k, v in model.items()} for _ in range(2)]
    for step in range(1, steps+1):
        idx = rng.integers(len(x), size=512)
        hidden = np.maximum(x[idx] @ model["w"]+model["b"], 0)
        logit = hidden @ model["out"]+model["bias"]
        grad = (1/(1+np.exp(-logit.clip(-30, 30)))-labels[idx])*weight[idx]/len(idx)
        back = grad[:, None]*model["out"]*(hidden > 0)
        gradients = dict(w=x[idx].T @ back, b=back.sum(axis=0),
                         out=hidden.T @ grad, bias=grad.sum(keepdims=True))
        adam(model, first, second, gradients, step, .004 if step <= .8*steps else .001)
    return model


def select(model, x):
    hidden = np.maximum(x @ model["w"]+model["b"], 0)
    return hidden @ model["out"]+model["bias"] > 0


def save(path, model):
    data = io.BytesIO()
    np.savez(data, **model)
    atomic_write(path, data.getvalue())


def load(path, size, *, width=12):
    shapes = dict(w=(size, width), b=(width,), out=(width,), bias=(1,))
    with np.load(path, allow_pickle=False) as src:
        model = {k: src[k] for k in shapes}
    if any(v.shape != shapes[k] or v.dtype != np.float32 or not np.isfinite(v).all()
           for k, v in model.items()):
        raise ValueError("Invalid gain model")
    return model
