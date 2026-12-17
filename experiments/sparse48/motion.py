"""Global descriptor matches and two distinct local motion hypotheses."""
import cv2 as cv
import numpy as np

from .risk import TILE


def correspondences(a, b):
    """Mutual, unambiguous ORB matches. No spatial window in descriptor search."""
    gray = [cv.cvtColor(im, cv.COLOR_RGB2GRAY) for im in (a, b)]
    detector = cv.ORB_create(nfeatures=2200, nlevels=5, edgeThreshold=12, fastThreshold=9)
    (ka, da), (kb, db) = [detector.detectAndCompute(im, None) for im in gray]
    if min(len(ka), len(kb)) < 2:
        return np.empty((0, 5), np.float32)
    matcher = cv.BFMatcher(cv.NORM_HAMMING)

    def match(x, y):
        return {m.queryIdx: (m.trainIdx, m.distance) for m, n in matcher.knnMatch(x, y, k=2)
                if m.distance < .8 * n.distance and m.distance <= 64}

    back = match(db, da)
    pairs = [(ka[i].pt, kb[j].pt, dist) for i, (j, dist) in match(da, db).items()
             if j in back and back[j][0] == i]
    if not pairs:
        return np.empty((0, 5), np.float32)
    p, q, distance = [np.asarray(x, np.float32) for x in zip(*pairs)]

    def refine(left, right, src, dst):
        corrected, ok, _ = cv.calcOpticalFlowPyrLK(
            left, right, src, dst.copy(), winSize=(13, 13), maxLevel=0,
            flags=cv.OPTFLOW_USE_INITIAL_FLOW)
        valid = (ok.ravel() != 0) & (np.linalg.norm(corrected - dst, axis=1) <= 3)
        return corrected, valid

    rq, vq = refine(*gray, p, q)
    rp, vp = refine(*gray[::-1], q, p)
    valid = vp & vq & (np.linalg.norm((rq-p) - (q-rp), axis=1) <= 1.5)
    center = (p+q+rp+rq) * .25
    delta = ((rq-p)+(q-rp)) * .25
    result = np.column_stack([center, delta, 1 - distance / 80])[valid]
    return result[np.lexsort((result[:, 1], result[:, 0]))]


def two_fields(matches, centers):
    """Vote for a dominant half-displacement and a separate second mode per tile."""
    count = len(centers)
    fields = np.zeros((count, 2, 2), np.float32)
    support = np.zeros((count, 2), np.float32)
    if not len(matches):
        return fields, support
    k = min(16, len(matches))
    for start in range(0, count, 256):
        sl = slice(start, start+256)
        diff = centers[sl, None] - matches[None, :, :2]
        d2 = np.einsum("ijk,ijk->ij", diff, diff)
        ids = np.argpartition(d2, k-1)[:, :k]
        dist = np.take_along_axis(d2, ids, axis=1)
        motion = matches[ids, 2:4]
        weights = matches[ids, 4] * np.exp(-dist / (2 * (1.5*TILE)**2))
        weights[dist > (4*TILE)**2] = 0
        diff = motion[:, :, None] - motion[:, None]
        neighbors = np.einsum("ijkl,ijkl->ijk", diff, diff) <= 1.5**2
        for layer in range(2):
            votes = (neighbors * weights[:, None]).sum(2)
            strongest = np.arange(len(ids)), votes.argmax(1)
            take = neighbors[strongest] * weights
            total = take.sum(1)
            vector = (motion * take[..., None]).sum(1) / np.maximum(total[:, None], 1e-8)
            fields[sl, layer] = vector
            support[sl, layer] = total
            weights[np.linalg.norm(motion - vector[:, None], axis=2) < 2] = 0
    return fields, support


def coordinates(ids, width):
    """24x24 selected tiles as 36 independent 4x4 cells in pixel coordinates."""
    cols = (width + TILE - 1) // TILE
    origin = np.stack((ids % cols, ids // cols), axis=1) * TILE
    offsets = np.indices((TILE, TILE))[::-1].transpose(1, 2, 0)
    cells = offsets.reshape(6, 4, 6, 4, 2).transpose(0, 2, 1, 3, 4).reshape(36, 16, 2)
    return origin.astype("f") + (TILE-1)/2, (origin[:, None, None] + cells).reshape(-1, 16, 2)


def sample(image, xy):
    # remap has a signed 16-bit output dimension limit.
    return np.concatenate([cv.remap(image, part.astype("f"), None, cv.INTER_LINEAR,
                                   borderMode=cv.BORDER_REPLICATE)
                           for part in np.array_split(xy, (len(xy)+16383)//16384)])
