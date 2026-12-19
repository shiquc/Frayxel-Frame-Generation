"""Sparse 2D correspondence and a shared confidence / displacement regressor."""

import io
from pathlib import Path

import cv2
import numpy as np

from frayxel.model import atomic_write
from frayxel.train import adam


CAP = 384
SHAPES = {"w": (14, 16), "b": (16,), "out": (16, 3), "bias": (3,)}


def points(image, changed):
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    corners = cv2.goodFeaturesToTrack(gray, CAP, .005, 5, mask=changed, blockSize=3)
    if corners is None:
        return np.empty((0, 2), np.int32)
    xy = corners[:, 0].astype(np.int32)
    valid = ((xy >= 4) & (xy < np.array(gray.shape[::-1])-4)).all(axis=1)
    return xy[valid]


def gather(image, xy, stride=1):
    y, x = np.mgrid[-1:2, -1:2].reshape(2, 9)*stride
    return image[xy[:, 1:2]+y, xy[:, 0:1]+x].astype(np.float32)/255


def propose(a, b):
    """Endpoints only. Mutual nearest descriptors give an integer displacement seed."""
    changed = cv2.bitwise_not(cv2.inRange(cv2.absdiff(a, b), (0, 0, 0), (15, 15, 15)))
    src, dst = points(a, changed), points(b, changed)
    if min(len(src), len(dst)) < 2:
        return np.empty((0, 4), np.int32), np.empty((0, 14), np.float32)
    da = gather(a, src, 2).reshape(len(src), -1)
    db = gather(b, dst, 2).reshape(len(dst), -1)
    # At most CAP x CAP small dot products. Keep both runner-up distances for ambiguity.
    d = np.sum(da*da, axis=1)[:, None] + np.sum(db*db, axis=1) - 2*(da @ db.T)
    np.maximum(d, 0, out=d)
    match = d.argmin(axis=1)
    i = np.flatnonzero((d.argmin(axis=0)[match] == np.arange(len(src))) &
                       (np.max(abs(dst[match]-src), axis=1) >= 3))
    j = match[i]
    dist = d[i, j].copy()
    d[i, j] = np.inf
    second = np.minimum(d.min(axis=1)[i], d.min(axis=0)[j])
    return describe(a, b, src[i], dst[j], dist, dist/(second+1e-6))


def grid_points(a, b, field, step):
    """Reuse the finest motion cells. Sample a bounded subset before ranking changes."""
    h, w = a.shape[:2]
    stride = max(1, int(np.ceil(np.sqrt(field.shape[0]*field.shape[1]/4096))))
    y, x = np.mgrid[stride//2:field.shape[0]:stride, stride//2:field.shape[1]:stride]
    left = np.column_stack((x.ravel(), y.ravel())).astype(np.int32)*step + step//2
    motion = np.rint(field[y, x, :2].reshape(-1, 2)).astype(np.int32)
    right = left + motion
    limit = np.array([w, h])-4
    valid = np.all((left >= 4) & (right >= 4) & (left < limit) & (right < limit), axis=1)
    valid &= np.max(abs(motion), axis=1) >= 3
    left, right = left[valid], right[valid]
    x, y = left.T
    change = np.max(abs(a[y, x].astype(np.int16)-b[y, x]), axis=1)
    keep = np.flatnonzero(change >= 16)
    keep = keep[np.argsort(-change[keep], kind="stable")[:CAP]]
    left, right = left[keep], right[keep]
    x, y = (right//step).T
    cycle = np.max(abs(right-left+field[y, x, 2:]), axis=1)
    dist = np.sum((gather(a, left, 2)-gather(b, right, 2))**2, axis=(1, 2))
    return describe(a, b, left, right, dist, cycle/4)


def describe(a, b, left, right, dist, ambiguity):
    pa, pb = gather(a, left), gather(b, right)
    # A local brightness-constancy equation supplies two signed motion features.
    # The network also sees the fit of four neighbouring motions.
    diff = pb-pa
    costs, slopes = [], []
    for axis in ((1, 0), (0, 1)):
        plus, minus = gather(b, right+axis), gather(b, right-axis)
        grad = (plus-minus)*.5
        slopes += [np.mean(diff*grad, axis=(1, 2))*100, np.mean(grad**2, axis=(1, 2))*100]
        costs += [np.mean(abs(p-pa), axis=(1, 2))*5 for p in (plus, minus)]
    stats = [dist*3, ambiguity, np.mean(abs(diff), axis=(1, 2))*5,
             np.max(abs(diff), axis=(1, 2))*3, np.mean(np.std(pa, axis=1), axis=1)*8,
             np.mean(np.std(pb, axis=1), axis=1)*8]
    features = np.stack(stats+slopes+costs, axis=1)
    return np.column_stack((left, right)), features.clip(-5, 5).astype(np.float32)


def predict(model, features):
    hidden = np.maximum(features @ model["w"] + model["b"], 0)
    scores = hidden @ model["out"] + model["bias"]
    confidence = 1/(1+np.exp(-np.clip(scores[:, 0], -30, 30)))
    return confidence, scores[:, 1:].clip(-1, 1)


def fit(x, target, steps=1600):
    rng = np.random.default_rng(909)
    params = {k: rng.normal(0, .24, shape).astype(np.float32) if len(shape) == 2
              else np.zeros(shape, np.float32) for k, shape in SHAPES.items()}
    first, second = [{k: np.zeros_like(v) for k, v in params.items()} for _ in range(2)]
    for step in range(1, steps+1):
        idx = rng.integers(len(x), size=256)
        features, y = x[idx], target[idx]
        hidden = np.maximum(features @ params["w"] + params["b"], 0)
        scores = hidden @ params["out"] + params["bias"]
        # Binary cross-entropy plus squared error on visible, correctly paired points.
        scores[:, 0] = 1/(1+np.exp(-scores[:, 0].clip(-30, 30)))
        grad = (scores-y)/len(idx)
        grad[:, 1:] *= 2*y[:, :1]
        back = (grad @ params["out"].T) * (hidden > 0)
        grads = {"out": hidden.T @ grad, "bias": grad.sum(axis=0),
                 "w": features.T @ back, "b": back.sum(axis=0)}
        adam(params, first, second, grads, step, .005 if step <= steps*.8 else .001)
    return params


def save(path, model, mode="points"):
    data = io.BytesIO()
    np.savez(data, mode=mode, **model)
    atomic_write(Path(path), data.getvalue())


def load(path, mode="points"):
    with np.load(path, allow_pickle=False) as data:
        if str(data["mode"]) != mode:
            raise ValueError("Motion proposal type does not match these weights")
        model = {k: data[k] for k in SHAPES}
    for k, v in model.items():
        if v.shape != SHAPES[k] or v.dtype != np.float32 or not np.isfinite(v).all():
            raise ValueError(f"Bad parameter {k}")
    return model
