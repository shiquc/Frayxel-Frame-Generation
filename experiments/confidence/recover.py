"""Offline secondary motion search. All inference takes only endpoints and SDK data."""
import cv2
import numpy as np


def contrast(a, b):
    return cv2.absdiff(a, b).max(axis=2)


def unexplained(a, b, motion, xy):
    # Reject clamped samples. Retain signed differences to distinguish the
    # object itself from the hole it leaves at the other end of the track.
    uv = xy + motion
    h, w = a.shape[:2]
    paired = cv2.remap(b, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    residual = cv2.subtract(a, paired, dtype=cv2.CV_32F)
    outside = (uv[:, :, 0] < 0) | (uv[:, :, 0] > w-1) | (uv[:, :, 1] < 0) | (uv[:, :, 1] > h-1)
    residual[outside] = 0
    strength = np.max(np.abs(residual), axis=2)
    return cv2.resize(cv2.cvtColor(residual, cv2.COLOR_RGB2GRAY), (w//2, h//2),
                      interpolation=cv2.INTER_AREA), strength


def detail(rgb):
    small = cv2.resize(rgb, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    return gray - cv2.GaussianBlur(gray, (9, 9), 2)


def tracks(a, b, grid):
    """Find a second local translation where the primary flow missed both endpoints."""
    h, w = a.shape[:2]
    xy = np.indices((h, w), dtype=np.float32)[::-1].transpose(1, 2, 0).copy()
    motion = cv2.resize(grid, (w, h))
    left, err_a = unexplained(a, b, motion[..., :2], xy)
    right, err_b = unexplained(b, a, motion[..., 2:], xy)
    da, db = detail(a), detail(b)
    # Each tile votes for even displacements from -48 to +48 pixels.
    votes = np.zeros(((h+95)//96, (w+95)//96, 49, 49), np.float32)
    for y in range(0, h, 96):
        for x in range(0, w, 96):
            patch = left[y//2:y//2+48, x//2:x//2+48]
            if cv2.norm(patch, cv2.NORM_L2SQR) < 64*patch.size:
                continue
            u, v = max(0, x//2-24), max(0, y//2-24)
            search = right[v:y//2+72, u:x//2+72]
            score = cv2.matchTemplate(search, patch, cv2.TM_CCORR_NORMED)
            # Check endpoint texture independently of the primary motion.
            # Combine adjacent offsets and penalize long tangential drift.
            texture = cv2.matchTemplate(db[v:y//2+72, u:x//2+72],
                                        da[y//2:y//2+48, x//2:x//2+48], cv2.TM_CCORR_NORMED)
            block = score + texture
            weight = block + 0.35*cv2.blur(block, (3, 3))
            yy, xx = 24+v-y//2, 24+u-x//2
            votes[y//96, x//96, yy:yy+score.shape[0], xx:xx+score.shape[1]] = np.where(
                score >= 0.10, np.maximum(0, weight-0.30), 0)
    # Coherent support in another tile helps an ambiguous thin silhouette.
    ry, rx = np.indices((49, 49), dtype=np.float32) - 24
    penalty = 0.009*(np.abs(rx)+np.abs(ry))
    for row, col in zip(*np.nonzero(votes.max(axis=(2, 3)) > 0)):
        neighbors = votes[max(0, row-1):row+2, max(0, col-1):col+2]
        own = votes[row, col]
        other = neighbors.sum(axis=(0, 1)) - own
        combined = own + 0.85*other - penalty
        combined[(own < 0.05) | (other < 0.09)] = 0
        _, peak, _, (i, j) = cv2.minMaxLoc(combined)
        if peak < 0.38:
            continue
        x, y = int(col)*96, int(row)*96
        dx, dy = 2*(i-24), 2*(j-24)
        y1, x1 = min(h, y+96), min(w, x+96)
        p = np.s_[y:y1, x:x1]
        q = np.s_[y+dy:y1+dy, x+dx:x1+dx]
        cost = contrast(a[p], b[q])
        # Only regions explained substantially better from both ends.
        prior = np.minimum(err_a[p], err_b[q])
        valid = (cost <= 30) & (prior > 16+cost.astype(np.float32))
        support = cv2.boxFilter(valid.astype(np.float32), -1, (5, 5))
        # Require neighboring pixels to confirm the alternative track.
        yy, xx = np.nonzero(valid & (support >= 0.30))
        if len(xx) < 24:
            continue
        yy, xx = yy+y, xx+x
        yield yy, xx, dy, dx, motion[yy, xx, :2], motion[yy+dy, xx+dx, 2:]


def shifted(y, x, displacement, scale, h, w):
    px = x + np.rint(displacement[:, 0]*scale).astype(int)
    py = y + np.rint(displacement[:, 1]*scale).astype(int)
    ok = (px >= 0) & (py >= 0) & (px < w) & (py < h)
    return py[ok], px[ok], ok


def recover(a, b, grid, original):
    """Compare foreground placement alone and with removal of displaced copies."""
    h, w = a.shape[:2]
    n = len(original)+1
    placed, clean = original.copy(), original.copy()
    groups = list(tracks(a, b, grid))
    for i, source in enumerate(original):
        t = (i+1)/n
        counts = np.zeros((h, w), np.uint16)
        for y, x, dy, dx, va, vb in groups:
            # The A tiles are disjoint. Reject colliding target samples.
            counts[y+round(dy*t), x+round(dx*t)] += 1
            for py, px, v, ratio, other in ((y, x, va, t, b), (y+dy, x+dx, vb, 1-t, a)):
                yy, xx, ok = shifted(py, px, v, 1, h, w)
                ty, tx, use = shifted(py[ok], px[ok], v[ok], ratio, h, w)
                # Drop the image of the foreground dragged along with the
                # background, using the other endpoint as a background hypothesis.
                if not np.any(use):
                    continue
                bg = other[yy[use], xx[use]]
                fg = a[y[ok][use], x[ok][use]]
                old = source[ty, tx]
                diff = cv2.absdiff(fg, bg).max(axis=1)
                close = cv2.absdiff(old, fg).max(axis=1) < diff
                # Both primary vectors must agree on background motion.
                cycle = np.linalg.norm(va[ok][use]+vb[ok][use], axis=1)
                close &= (cycle < 2) & (diff > 48)
                clean[i, ty[close], tx[close]] = bg[close]
        for y, x, dy, dx, _, _ in groups:
            ty, tx = y+round(dy*t), x+round(dx*t)
            unique = counts[ty, tx] == 1
            rgb = cv2.addWeighted(a[y, x], 1-t, b[y+dy, x+dx], t, 0)
            for dst in (placed, clean):
                dst[i, ty[unique], tx[unique]] = rgb[unique]
    return placed, clean
