"""Compare identical students on the same crops, with and without an offline teacher."""
import argparse
from pathlib import Path
import time

import numpy as np
import torch

from .student import Student

GROUPS = ("games", "maze", "maze120", "synthetic")


def batches(groups, steps, size=64, count=6):
    rng = np.random.default_rng(490)
    for _ in range(steps):
        patches = []
        for g in rng.choice(4, count, p=[.16, .23, .23, .38]):
            frames = groups[g][rng.integers(len(groups[g]))]
            h, w = frames.shape[1:3]
            y, x = rng.integers([h-size+1, w-size+1])
            crop = frames[:, y:y+size, x:x+size]
            if rng.random() < .5:
                crop = crop[:, ::-1]
            if rng.random() < .5:
                crop = crop[:, :, ::-1]
            patches.append(crop)
        yield torch.from_numpy(np.stack(patches)).permute(1, 0, 4, 2, 3).float().div_(255)


def robust(error):
    return (error.square() + 1e-6).sqrt()


def objective(pred, ref):
    d = pred-ref
    return robust(d) + .25*sum(robust(d - d.roll(1, dims=axis)) for axis in (2, 3))


def train(root, dest, steps=1200):
    torch.set_num_threads(4)
    torch.manual_seed(490)
    groups = [[np.load(path) for path in sorted((root/g).glob("*.npy"))] for g in GROUPS]
    if not all(groups):
        raise ValueError("Missing training partition")
    print("groups", list(map(len, groups)), flush=True)
    dest.mkdir(parents=True, exist_ok=False)
    nets = {key: Student() for key in ("direct", "distill", "selective")}
    for net in nets.values():
        net.load_state_dict(nets["direct"].state_dict())
    opt = torch.optim.AdamW([p for net in nets.values() for p in net.parameters()], lr=.002)
    print("parameters", sum(p.numel() for p in nets["direct"].parameters()), flush=True)
    start = time.perf_counter()
    for step, (a, b, flow, mid, teacher) in enumerate(batches(groups, steps), 1):
        if step == steps*3//4 + 1:
            opt.param_groups[0]["lr"] = .0005
        opt.zero_grad(set_to_none=True)
        # Only in the selective branch. Ground truth is available during training.
        better = (teacher-mid).abs().mean(1, keepdim=True) < (flow-mid).abs().mean(1, keepdim=True)
        losses = []
        for name, model in nets.items():
            pred = model(a, b, flow)
            loss = objective(pred, teacher if name == "distill" else mid)
            if name == "selective":
                extra = .5 * better.float()
                loss = (1-extra)*loss + extra*objective(pred, teacher)
            loss = loss[:, :, 5:-5, 5:-5].mean()
            loss.backward()
            losses.append(loss.item())
        opt.step()
        if step in (1, 25) or step % 200 == 0:
            print(step, round(time.perf_counter()-start, 2), losses, flush=True)
    for name, model in nets.items():
        torch.save(model.state_dict(), dest/f"{name}.pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--steps", type=int, default=1200)
    train(**vars(parser.parse_args()))
