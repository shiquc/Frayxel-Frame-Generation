"""Compare learned motion with sparse dev42 motion using the same RGB sampler."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from frayxel.data import read_rgb
from frayxel.gpu import D3D11
from frayxel.sequences import contour_counts, contours
from .cache import probe, samples
from .infer import load_network
from .model import resize, warp


def optimal_mix(u, v, target):
    """Per-pixel RGB projection onto the segment [u,v]. Evaluation only."""
    d = u - v
    t = ((target - v) * d).sum(0) / d.square().sum(0).clamp_min(1e-12)
    return v + t.clamp(0, 1) * d


@torch.inference_mode()
def predictions(net, teacher, a, target, b):
    h, w = a.shape[:2]
    pair = torch.from_numpy(np.stack((a, b))).permute(0, 3, 1, 2).float() / 255
    truth = torch.from_numpy(target).permute(2, 0, 1).float() / 255
    mid, _, flow, _ = net(pair[:1], pair[1:], fields=True)
    pair = F.pad(pair, (0, -w % 8, 0, -h % 8), mode="replicate")
    rows, cols = flow.shape[-2:]
    grid = (np.minimum(np.arange(rows)*4 + 2, h-1)[:, None]*w +
            np.minimum(np.arange(cols)*4 + 2, w-1))
    offsets, _ = samples(teacher, a, b, grid)
    reference = torch.from_numpy(offsets.reshape(rows, cols, 2, 2)).permute(2, 3, 0, 1)
    images = {"net": mid[0]}
    for label, motion in (("net", flow * 4), ("teacher", reference)):
        u, v = warp(pair, resize(motion, pair.shape[-2:]))[:, :, :h, :w]
        images[label + "Equal"] = (u + v) * .5
        images[label + "Oracle"] = optimal_mix(u, v, truth)
    for label, im in images.items():
        yield label, im.permute(1, 2, 0).mul(255).round().clamp(0, 255).byte().contiguous().numpy()


def evaluate(weights, root, output, limit):
    net = load_network(weights)
    paths = sorted(root.rglob("a.png"))
    if not paths or limit < 1:
        raise ValueError("Expected triplets and a positive sample limit")
    with probe() as teacher, D3D11(luma8=True) as gpu, output.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["key", "model", "sse", "channels", "extra", "missing", "edges"])
        for i in np.linspace(0, len(paths)-1, min(limit, len(paths)), dtype=int):
            folder = paths[i].parent
            a, y, b = [read_rgb(folder / name) for name in ("a.png", "mid.png", "b.png")]
            ref = contours(y)
            images = {"mean": cv2.addWeighted(a, .5, b, .5, 0),
                      "flow": gpu.interpolate(a, b, flow_only=True)}
            images.update(predictions(net, teacher, a, y, b))
            for label, image in images.items():
                writer.writerow([folder.relative_to(root).as_posix(), label,
                                 int(cv2.norm(image, y, cv2.NORM_L2SQR)), y.size,
                                 *contour_counts(image, ref)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--limit", type=int, default=12)
    torch.set_num_threads(4)
    evaluate(**vars(parser.parse_args()))
