"""CPU reference implementation. Arrays are H x W x 3 uint8 in RGB order."""

import cv2
import numpy as np

from .model import load_model, predict


def validate(a, b):
    if a.shape != b.shape or a.ndim != 3 or a.shape[2] != 3:
        raise ValueError("Expected two RGB images with identical dimensions")
    if a.dtype != np.uint8 or b.dtype != np.uint8:
        raise ValueError("Expected uint8 RGB")
    if min(a.shape[:2]) < 32 or max(a.shape[:2]) > 16384:
        raise ValueError("Each image dimension must be between 32 and 16384")


def sample(image, xy):
    return cv2.remap(image, xy, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def outside(xy, width, height):
    x, y = xy[..., 0], xy[..., 1]
    return (x < 0) | (y < 0) | (x > width - 1) | (y > height - 1)


def magnitude(vector):
    return cv2.magnitude(vector[..., 0], vector[..., 1])


def difference(a, b):
    return cv2.absdiff(a, b).max(axis=2).astype(np.float32) / 255


def candidate(grid, source, other, forward, backward):
    h, w = source.shape[:2]
    # Invert p_mid = p_source + 0.5 * flow(p_source) by fixed-point iteration.
    position = grid - 0.5 * sample(forward, grid)
    position = grid - 0.5 * sample(forward, position)
    motion = sample(forward, position)
    endpoint = position + motion
    color = sample(source, position)
    reverse = sample(backward, endpoint)
    distance = magnitude(motion)
    features = [
        difference(color, sample(other, endpoint)),
        np.minimum(magnitude(motion + reverse) / (1 + 0.1 * distance), 4),
        np.minimum(magnitude(position + 0.5 * motion - grid), 4),
        np.minimum(distance / 16, 4),
        outside(endpoint, w, h),
    ]
    return color, features, outside(position, w, h)


def tiles(a, b, rows=64):
    validate(a, b)
    h, w = a.shape[:2]
    gray_a = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    gray_b = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY)
    preset = cv2.DISOPTICAL_FLOW_PRESET_FAST
    ab = cv2.DISOpticalFlow_create(preset).calc(gray_a, gray_b, None)
    ba = cv2.DISOpticalFlow_create(preset).calc(gray_b, gray_a, None)
    for top in range(0, h, rows):
        section = slice(top, min(top + rows, h))
        y, x = np.mgrid[section, :w]
        grid = np.stack((x, y), axis=-1).astype(np.float32)
        left, fl, invalid_l = candidate(grid, a, b, ab, ba)
        right, fr, invalid_r = candidate(grid, b, a, ba, ab)
        common = [difference(left, right), difference(a[section], b[section])]
        left_features = np.stack([*fl, *common, invalid_l], axis=-1)
        right_features = np.stack([*fr, *common, invalid_r], axis=-1)
        features = np.stack((left_features, right_features), axis=2)
        raw = (a[section].astype(np.float32) + b[section]) * 0.5
        colors = np.stack((left, right, raw), axis=2) / 255
        yield section, features.reshape(-1, 2, 8), colors.reshape(-1, 3, 3)


def interpolate(a, b, model=None, *, flow_only=False):
    """Synthesize t=0.5. Pass a loaded model to reuse weights across frame pairs."""
    validate(a, b)
    if np.array_equal(a, b):
        return a.copy()
    if model is None and not flow_only:
        model = load_model()
    result = np.empty_like(a)
    for section, features, colors in tiles(a, b):
        if flow_only:
            pixels = colors[:, :2].mean(axis=1)
        else:
            pixels = predict(features, colors, model)[0]
        result[section] = np.rint(pixels * 255).clip(0, 255).astype(np.uint8).reshape(result[section].shape)
    return result
