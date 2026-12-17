"""Learn an offline mixing control using only training triplets and both predictions."""
import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
import torch
from torch import nn

from .hybrid import features, pool
from .train import GROUPS


def fit(root, out):
    torch.manual_seed(491)
    torch.set_num_threads(3)
    rng = np.random.default_rng(491)
    rows = []
    for group in GROUPS:
        paths = sorted((root/group).glob("*.npy"))
        if not paths:
            raise ValueError(f"Missing training group {group}")
        for path in paths:
            a,b,f,y,t = np.load(path)
            x = features(a, b, f, t)
            u = t.astype("f") - f
            v = y.astype("f") - f
            xx = np.concatenate([x, pool((u*u).mean(2))[..., None],
                                 pool((u*v).mean(2))[..., None]], axis=2).reshape(-1, x.shape[-1]+2)
            rows.append(xx[rng.choice(len(xx), min(2048,len(xx)), replace=False)])
        print(group, len(paths), flush=True)
    data = np.concatenate(rows)
    x = data[:, :-2]
    center = x.mean(0, dtype="d").astype("f")
    scale = x.std(0, dtype="d").astype("f").clip(.001)
    X = torch.from_numpy((x-center)/scale)
    Y = torch.from_numpy(data[:, -2:].copy()) / 255
    net = nn.Sequential(nn.Linear(x.shape[1], 24), nn.ReLU(), nn.Linear(24,16), nn.ReLU(), nn.Linear(16,1))
    opt = torch.optim.AdamW(net.parameters(), lr=.003)
    for i in range(1800):
        if i == 1350:
            opt.param_groups[0]["lr"] = .00075
        ids = torch.randint(len(X), (1024,))
        w = net(X[ids]).flatten().sigmoid()
        loss = (Y[ids,0]*w.square() - 2*Y[ids,1]*w).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
    weights = dict(mean=center, std=scale)
    for i, layer in enumerate(net[::2]):
        weights[f"w{i}"] = layer.weight.detach().numpy().T.copy()
        weights[f"b{i}"] = layer.bias.detach().numpy()
    np.savez(out, **weights)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    cv.setNumThreads(2)
    fit(**vars(parser.parse_args()))
