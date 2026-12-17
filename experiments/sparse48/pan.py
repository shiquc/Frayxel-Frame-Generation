"""Optional full-frame propagation for independently verified, large translations."""
import cv2 as cv
import numpy as np


def pan_vector(matches, shape):
    """Reject small motion, sparse clusters and disagreement between image regions."""
    if len(matches) < 24:
        return None
    h, w = shape[:2]
    half = np.median(matches[:, 2:4], axis=0)
    if np.linalg.norm(half) < 18 or np.any(np.abs(half) > np.array([w, h]) * .25):
        return None
    agree = np.linalg.norm(matches[:, 2:4] - half, axis=1) <= 1
    if agree.mean() < .8:
        return None
    points = matches[agree, :2]
    quadrant = (points[:, 0] >= w/2).astype(int) + 2*(points[:, 1] >= h/2)
    if np.min(np.bincount(quadrant, minlength=4)) < 3:
        return None
    return np.median(matches[agree, 2:4], axis=0)


def propagate(a, b, matches):
    """Return None unless descriptor consensus also passes a photometric check."""
    half = pan_vector(matches, a.shape)
    if half is None:
        return None
    h, w = a.shape[:2]
    x, y = np.meshgrid(np.arange(w, dtype="f"), np.arange(h, dtype="f"))
    dx, dy = half
    valid = (x >= abs(dx)) & (x <= w-1-abs(dx)) & (y >= abs(dy)) & (y <= h-1-abs(dy))
    left = cv.remap(a, x-dx, y-dy, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    right = cv.remap(b, x+dx, y+dy, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    error = cv.absdiff(left, right).mean(2)
    if (error[valid] <= 12).mean() < .9:
        return None
    locked = (np.minimum(a, b).min(2) >= 217) & (cv.absdiff(a, b).max(2) < 32)
    return cv.addWeighted(left, .5, right, .5, 0), valid & ~locked & (error <= 20)
