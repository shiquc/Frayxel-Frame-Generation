"""Train the two-scale model on the four authorized training partitions."""
import argparse
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from .model import Midpoint


def load_cache(root):
    groups = []
    for name in ("games", "maze", "maze120", "synthetic"):
        rows = []
        for path in sorted((root / name).glob("*.npz")):
            with np.load(path) as sample:
                rows.append((sample["rgb"], sample["field"]))
        if not rows:
            raise ValueError(f"No cached training samples in {root / name}")
        groups.append(rows)
        print(name, len(rows), flush=True)
    return groups


def batch(groups, rng, count, size):
    images, fields = [], []
    for group in rng.choice(4, count, p=[.16, .23, .23, .38]):
        rgb, teacher = groups[group][rng.integers(len(groups[group]))]
        h, w = rgb.shape[1:3]
        y, x = rng.integers([(h-size)//4+1, (w-size)//4+1])
        patch = rgb[:, 4*y:4*y+size, 4*x:4*x+size]
        field = teacher[y:y+size//4, x:x+size//4].astype(np.float32)
        if rng.random() < .5:
            patch, field = patch[:, :, ::-1], field[:, ::-1]
            field[..., [0, 2]] *= -1
        if rng.random() < .5:
            patch, field = patch[:, ::-1], field[::-1]
            field[..., [1, 3]] *= -1
        images.append(patch)
        fields.append(field)
    a, target, b = torch.from_numpy(np.stack(images)).permute(1, 0, 4, 2, 3).float().div_(255)
    field = torch.from_numpy(np.stack(fields)).permute(0, 3, 1, 2)
    offsets = torch.cat(field[:, :4].chunk(2, 1), 0) / 4
    confidence = torch.cat(field[:, 4:].chunk(2, 1), 0)
    return a, target, b, offsets, confidence


def loss_fn(net, sample, weight):
    a, target, b, offsets, confidence = sample
    mid, coarse, fine, _ = net(a, b, fields=True)
    error = (mid - target)[:, :, 8:-8, 8:-8]
    photo = (error.square() + 1e-6).sqrt().mean()
    edge = sum(error.diff(dim=i).abs().mean() for i in (2, 3))
    def supervise(predicted, expected, conf):
        penalty = F.smooth_l1_loss(predicted, expected, reduction="none")
        return (penalty * conf)[:, :, 1:-1, 1:-1].mean()
    teacher = supervise(fine, offsets, confidence)
    teacher += supervise(coarse, F.avg_pool2d(offsets, 2)/2, F.avg_pool2d(confidence, 2))
    return photo + .2*edge + weight*teacher, torch.stack((photo, edge, teacher)).detach()


def train(root, out, steps=1600, threads=4):
    torch.set_num_threads(threads)
    torch.manual_seed(470)
    rng = np.random.default_rng(470)
    net = Midpoint()
    opt = torch.optim.AdamW(net.parameters(), lr=.002)
    print("parameters", sum(p.numel() for p in net.parameters()))
    groups = load_cache(root)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(net.state_dict(), out / "step0.pt")
    start, metrics, count = time.perf_counter(), torch.zeros(3), 0
    for step in range(1, steps+1):
        if step == 1201:
            opt.param_groups[0]["lr"] = .0005
        opt.zero_grad(set_to_none=True)
        loss, scores = loss_fn(net, batch(groups, rng, 6, 96), .035 if step <= 800 else .01)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1., error_if_nonfinite=True)
        opt.step()
        metrics += scores
        count += 1
        if step in (1, 20, 50) or step % 100 == 0 or step == steps:
            print(step, round(time.perf_counter()-start, 2), (metrics/count).tolist(), flush=True)
            metrics.zero_()
            count = 0
        if step in (100, 400, 800, 1200, steps):
            torch.save(net.state_dict(), out / f"step{step}.pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("training"))
    parser.add_argument("--out", type=Path, default=Path("weights"))
    parser.add_argument("--steps", type=int, default=1600)
    parser.add_argument("--threads", type=int, default=4)
    train(**vars(parser.parse_args()))
