"""Render short, deterministic driving sequences for midpoint regression tests."""

import argparse
import math
from pathlib import Path

import cv2
import numpy as np

from .data import write_rgb


SHOTS = ("bend", "merge", "fence")


def render(shot, frame, seed=42, width=960, *, track_posts=False):
    """Render time frame/60 s, optionally returning post IDs and 2x raster bounds."""
    if shot not in SHOTS or not 0 <= frame <= 64 or seed < 0:
        raise ValueError("Unknown shot, frame outside 0..64 or negative seed")
    if width % 16 or not 320 <= width <= 1920:
        raise ValueError("Use a width divisible by 16, from 320 to 1920")
    if track_posts and shot != "fence":
        raise ValueError("Only the fence shot has tracked posts")
    rng = np.random.default_rng(seed)
    # Twice the output resolution in each dimension for thin, slanted edges.
    w, h = width * 2, width * 9 // 8
    f, horizon = .74 * w, .42 * h
    t = frame / 60
    phase = rng.uniform(-.3, .3)
    distance = t * {"bend": 42, "merge": 32, "fence": 48}[shot] + rng.uniform(0, 6)
    turn = {"bend": 9, "merge": 1.5, "fence": 3}[shot]

    def road(z):
        return turn * math.sin(z / 31 + phase)

    offset = 3.8 if shot == "fence" else .75 * math.sin(3 * t + phase)
    camera = road(distance) + offset
    heading = (road(distance + 14) - road(distance)) / 14
    if shot == "bend":
        heading += .17 * math.sin(5 * t + phase)

    def project(x, y, z):
        scale = f / (z - distance)
        return (round(w / 2 + scale * (road(z) + x - camera) - f * heading),
                round(horizon + (1.65 - y) * scale))

    img = np.empty((h, w, 3), np.uint8)
    top = round(horizon)
    img[:top] = np.linspace((60, 140, 209), (247, 220, 178), top)[:, None]
    img[top:] = (105, 137, 86)

    labels = None
    post = 0

    def poly(color, points):
        points = np.array(points, np.int32)
        cv2.fillConvexPoly(img, points, color, cv2.LINE_AA)
        if labels is not None:
            cv2.fillConvexPoly(labels, points, post)

    def panel(x0, x1, y0, y1, z, color):
        poly(color, [project(x, y, z) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])

    def strip(x0, x1, z, end, color, height=0):
        poly(color, [project(x, height, depth) for x, depth in
                     ((x0, z), (x1, z), (x1, end), (x0, end))])

    # A distant skyline, two rows of trees and a segmented road in world space.
    for i in range(-23, 24):
        x, z, roof = i * 9, 213 + rng.uniform(-8, 8), rng.uniform(8, 43)
        panel(x, x + 8, 0, roof, z, (113 + i % 4 * 9, 145, 164))
        for level in range(3, int(roof), 4):
            panel(x + 1, x + 6, level, level + 1, z, (176, 192, 197))
    # Objects closer than a metre project below or outside the image.
    near = int(distance) + 1
    for z in range(182, near - 1, -1):
        start = max(z, distance + .8)
        strip(-6, 6, start, z + 1, (57, 65, 76) if z % 16 else (61, 69, 79))
        for side in (-1, 1):
            strip(side * 5.5, side * 5.65, start, z + 1, (249, 223, 152))
            strip(side * 5.8, side * 6.2, start, z + 1,
                  (209, 65, 46) if z % 6 < 3 else (239, 233, 205))
            if z % 8 < 3:
                strip(side * 1.75, side * 1.86, start, z + 1, (232, 235, 229))
            if z % 5 == 0 and z > distance + 2:
                x = side * (8.8 + (z * 13 + seed + side) % 6)
                height = 6 + (z * 7 + seed) % 5
                panel(x - .25, x + .25, 0, 4, z, (83, 68, 55))
                for y in (2, 3.5, 5):
                    radius = (7 - y) * .46
                    tip = project(x, height + .6 * y - 3, z)
                    a, b = project(x - radius, y, z), project(x + radius, y, z)
                    poly((28 + z % 23, 75 + y * 8, 77),
                         [a, tip, b])
                    poly((59 + z % 23, 88 + y * 8, 81), [a, tip, project(x + .2, y, z)])

    # A tiled noise field fixed to the asphalt, sampled by inverse projection.
    texture = rng.integers(80, 176, (256, 256), dtype=np.uint8)
    rows = np.arange(top + 8, h, dtype=np.float32)[:, None]
    depth = 1.65 * f / (rows - horizon)
    world_z = distance + depth
    world_x = (np.arange(w, dtype=np.float32) / f - w / (2 * f) + heading) * depth + camera
    uv = np.empty((*world_x.shape, 2), np.float32)
    uv[..., 0], uv[..., 1] = world_x * 18, world_z * 18
    grain = cv2.remap(texture, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    surface = img[top + 8:]
    road_mask = (surface[:, :, 0] == 57) | (surface[:, :, 0] == 61)
    noise = (grain.astype(np.float32) - 128) * np.minimum(.43, 3 / depth)
    surface[:] = np.clip(surface.astype(np.int16) + (noise * road_mask).astype(np.int16)[..., None], 0, 255)

    def car(x, z, paint):
        # Draw the visible flank, roof, rear window, tyres and rear fascia.
        side = 1 if camera > road(z) + x else -1
        strip(x - 1.15, x + 1.15, z - .2, z + 4.5, (34, 40, 49))
        poly(tuple(int(v * .65) for v in paint),
             [project(x + side, y, depth) for y, depth in
              ((.23, z), (.23, z + 4), (.96, z + 4), (1.04, z))])
        poly((30, 48, 58), [project(x + side * dx, y, z + dz) for dx, y, dz in
                            ((.94, .97, .08), (.68, 1.48, 1.18), (.68, 1.48, 2.65), (.94, .95, 3.5))])
        for dz in (.65, 3.3):
            centre = project(x + side, .31, z + dz)
            radius = max(1, round(.31 * f / (z + dz - distance)))
            for scale, color in ((1, (19, 23, 30)), (.52, (129, 143, 150))):
                axes = (round(radius * .31 * scale), round(radius * scale))
                cv2.ellipse(img, centre, axes, 0, 0, 360, color, -1, cv2.LINE_AA)
                if labels is not None:
                    cv2.ellipse(labels, centre, axes, 0, 0, 360, 0, -1)
        poly(paint, [project(x + a, y, z + dz) for a, y, dz in
                     ((-1, .9, 0), (-.7, 1.52, 1.2), (.7, 1.52, 1.2), (1, .9, 0))])
        poly((28, 47, 66), [project(x + a, y, z + dz) for a, y, dz in
                            ((-.84, 1, .2), (-.63, 1.44, 1.1), (.63, 1.44, 1.1), (.84, 1, .2))])
        for dx in (-.8, .8):
            panel(x + dx - .15, x + dx + .15, 0, .5, z, (19, 23, 30))
        panel(x - 1, x + 1, .23, 1, z, paint)
        panel(x - .98, x + .98, .27, .4, z, (35, 39, 48))
        panel(x - .93, x + .93, .68, .88, z, (88, 30, 31))
        for dx in (-.72, .72):
            panel(x + dx - .18, x + dx + .18, .73, .84, z, (255, 94, 55))
        panel(x - .24, x + .24, .44, .59, z, (249, 221, 156))

    lateral = 3 * math.cos(4 * t + phase) if shot == "merge" else .9 * math.sin(3 * t)
    traffic = [(-3.4, distance + 39 - 8 * t, (194, 207, 220)),
               (1.4, distance + 22 + 3 * t, (39, 158, 192)),
               (lateral, distance + 10 - 3 * t, (242, 135, 36))]

    # Repeating foreground occluders, with a denser barrier on the fast straight.
    if track_posts:
        labels = np.zeros((h, w), np.uint8)
        boxes = {}
    for z in range(148, near, -1):
        for vehicle in traffic:
            if z == int(vehicle[1]):
                car(*vehicle)
        for side in (-1, 1):
            x = 6.5 * side
            fence = shot == "fence" and side == 1
            if z % (2 if fence else 4) == 0:
                if track_posts and fence:
                    # Fixed world depth identifies the same post across camera positions.
                    post = z
                    boxes[z] = (*project(x - .07, 2.7, z), *project(x + .07, 0, z))
                panel(x - .07, x + .07, 0, 2.7 if fence else 1, z, (47, 57, 67))
                panel(x - .055, x + .055, .76, .93, z, (255, 166, 45))
                post = 0
            for y in ((.5, 1.3, 2.5) if fence else (.5,)):
                poly((171, 184, 191), [project(x, y + dy, z + dz) for dy, dz in
                                       ((0, 0), (.13, 0), (.13, 1), (0, 1))])
    rgb = cv2.resize(img, (width, h // 2), interpolation=cv2.INTER_AREA)
    if track_posts:
        # Never average IDs. Discard mixed pixels at silhouettes and occluders.
        cells = labels.reshape(h // 2, 2, width, 2)
        low = cells.min(axis=(1, 3))
        low[low != cells.max(axis=(1, 3))] = 0
        return rgb, low, boxes
    return rgb


def generate(root, seed=42, width=960, count=16):
    """Each shot shares endpoint frames, but never forms a link with another shot."""
    root = Path(root)
    if not 1 <= count <= 32:
        raise ValueError("Expected 1 to 32 triplets per shot")
    if root.exists():
        raise ValueError("Choose a new output directory")
    for shot in SHOTS:
        a = render(shot, 0, seed, width)
        for i in range(1, count * 2, 2):
            mid, b = (render(shot, j, seed, width) for j in (i, i + 1))
            folder = root / "road" / shot / f"{i:05d}"
            for name, image in zip(("a", "mid", "b"), (a, mid, b)):
                write_rgb(folder / f"{name}.png", image)
            a = b


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--count", type=int, default=16, help="triplets per shot")
    args = parser.parse_args()
    try:
        generate(args.directory, args.seed, args.width, args.count)
    except (OSError, ValueError) as error:
        parser.error(str(error))
