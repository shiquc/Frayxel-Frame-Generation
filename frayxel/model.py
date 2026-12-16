"""A shared 8 -> 12 -> 1 visibility scorer for the two warped candidates."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

SCHEMA = "frayxel-dis-midpoint-v1"
DEFAULT_MODEL = Path(__file__).with_name("starter.json")
GPU_MODEL = Path(__file__).with_name("motion.json")
SHAPES = {"w": (8, 12), "b": (12,), "out": (12,), "bias": (1,)}


def initialize(seed):
    rng = np.random.default_rng(seed)
    return {
        "w": rng.normal(0, 0.35, SHAPES["w"]).astype(np.float32),
        "b": np.zeros(12, np.float32),
        "out": rng.normal(0, 0.15, 12).astype(np.float32),
        "bias": np.ones(1, np.float32),
    }


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def save_model(path, params, metadata):
    model = {"schema": SCHEMA, "metadata": metadata,
             "weights": {key: value.tolist() for key, value in params.items()}}
    atomic_write(path, (json.dumps(model, indent=2, allow_nan=False) + "\n").encode())


def load_model(path=DEFAULT_MODEL):
    return _parse_model(Path(path).read_bytes())


def _parse_model(data):
    model = json.loads(data)
    if model["schema"] != SCHEMA:
        raise ValueError("Incompatible Frayxel model format")
    params = {}
    for key, shape in SHAPES.items():
        value = np.asarray(model["weights"][key], dtype=np.float32)
        if value.shape != shape or not np.isfinite(value).all():
            raise ValueError(f"Invalid model parameter: {key}")
        params[key] = value
    return params


def export_scaled(source, output, scale, *, motion_scale=1.0, score_bias=0.0):
    """Fold input motion scaling and output calibration into inference weights."""
    output = Path(output)
    if output.suffix.lower() != ".json" or output.exists():
        raise ValueError("Choose a new .json output path")
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Score scale must be finite and positive")
    if not np.isfinite(motion_scale) or motion_scale <= 0 or not np.isfinite(score_bias):
        raise ValueError("Expected positive motion scale and finite score bias")
    data = Path(source).read_bytes()
    params = _parse_model(data)
    # The third logit stays zero. Invalid candidates are masked after scaling.
    with np.errstate(over="raise", invalid="raise"):
        factor, motion, shift = np.float32([scale, motion_scale, score_bias])
        if not np.isfinite([factor, motion, shift]).all() or min(factor, motion) <= 0:
            raise ValueError("Expected finite float32 calibration and positive scales")
        # Feature 3 is the capped displacement magnitude in both directions.
        params["w"][3] *= motion
        for key in ("out", "bias"):
            params[key] *= factor
        params["bias"] += shift
    save_model(output, params, {"source_sha256": hashlib.sha256(data).hexdigest(),
                                  "score_scale": float(factor), "motion_scale": float(motion),
                                  "score_bias": float(shift)})


def predict(features, colors, params):
    # Two shared logits plus a fixed zero logit for the unwarped midpoint.
    hidden = np.tanh(features @ params["w"] + params["b"])
    scores = hidden @ params["out"] + params["bias"]
    # Feature 7 flags missing source samples. Never use a padded border as evidence.
    scores = np.where(features[..., 7] > 0, -1e9, scores)
    scores = np.column_stack((scores, np.zeros(len(scores), np.float32)))
    weights = np.exp(scores - scores.max(axis=1, keepdims=True))
    weights /= weights.sum(axis=1, keepdims=True)
    result = np.einsum("nc,nck->nk", weights, colors)
    return result, weights, hidden


def _pair_loss(features, colors, target, hidden, output):
    """Teach relative warp scores using the target's projection onto the RGB segment."""
    direction = colors[:, 0] - colors[:, 1]
    energy = np.mean(direction ** 2, axis=1)
    projection = np.mean((target - colors[:, 1]) * direction, axis=1)
    share = np.clip(projection / np.maximum(energy, 1e-12), 0, 1)
    # Bound the influence of high-contrast outliers and ignore unavailable pairs.
    confidence = energy / (0.01 + energy) * 0.02
    confidence[(features[..., 7] > 0).any(axis=1)] = 0
    delta = (hidden[:, 0] - hidden[:, 1]) @ output
    # Logistic cross entropy on the score difference. The common bias cancels.
    loss = np.logaddexp(0, delta) - share * delta
    prob = 1 / (1 + np.exp(-np.clip(delta, -70, 70)))
    return (confidence * loss).mean(), confidence, prob - share


def gradients(features, colors, target, params, squared_weight=0.0, flow_weight=0.0, *, pair_weight=0.0):
    result, weights, hidden = predict(features, colors, params)
    residual = result - target
    # Charbonnier loss behaves like absolute error, with a smooth minimum.
    smooth = np.sqrt(residual ** 2 + 1e-5)
    d_rgb = residual / smooth / residual.size
    if squared_weight:
        # Increase the influence of large colour errors during training only.
        smooth += squared_weight * residual ** 2
        d_rgb += (2 * squared_weight / residual.size) * residual
    if flow_weight:
        # Penalize excess RGB error only where fusion loses to the two-warp
        # average. The reference blend is independent of the learned scores.
        flow_error = (colors[:, 0] + colors[:, 1]) * 0.5 - target
        excess = (residual ** 2 - flow_error ** 2).mean(axis=1, keepdims=True)
        smooth += flow_weight * np.maximum(excess, 0)
        d_rgb += (2 * flow_weight / residual.size) * residual * (excess > 0)
    loss = float(smooth.mean())
    pair_derivative = None
    if pair_weight:
        term, confidence, derivative = _pair_loss(features, colors, target, hidden, params["out"])
        loss += pair_weight * float(term)
        pair_derivative = (pair_weight / len(target)) * confidence * derivative
    return loss, _backward(colors, features, params, result, weights, hidden, d_rgb, pair_derivative)


def difference_gradients(features, colors, target, params):
    """Match signed RGB differences between two neighbours in space or time."""
    features = features.reshape(-1, 2, 8)
    colors = colors.reshape(-1, 3, 3)
    result, weights, hidden = predict(features, colors, params)
    errors = (result - target.reshape(-1, 3)).reshape(-1, 2, 3)
    delta = errors[:, 1] - errors[:, 0]
    smooth = np.sqrt(delta ** 2 + 1e-5)
    derivative = delta / smooth / delta.size
    d_rgb = np.stack((-derivative, derivative), axis=1).reshape(-1, 3)
    return float(smooth.mean()), _backward(colors, features, params, result, weights, hidden, d_rgb)


# Keep the original entry point for temporal training scripts.
temporal_gradients = difference_gradients


def _backward(colors, features, params, result, weights, hidden, d_rgb, pair_derivative=None):
    d_score = weights[:, :2] * np.einsum(
        "nck,nk->nc", colors[:, :2] - result[:, None, :], d_rgb
    )
    if pair_derivative is not None:
        d_score[:, 0] += pair_derivative
        d_score[:, 1] -= pair_derivative
    d_hidden = d_score[..., None] * params["out"] * (1 - hidden ** 2)
    grads = {
        "w": features.reshape(-1, 8).T @ d_hidden.reshape(-1, 12),
        "b": d_hidden.sum(axis=(0, 1)),
        "out": np.einsum("nc,nch->h", d_score, hidden),
        "bias": np.array([d_score.sum()], np.float32),
    }
    return grads
