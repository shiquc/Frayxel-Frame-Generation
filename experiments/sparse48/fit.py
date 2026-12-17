"""CPU training only. Inference uses NumPy and OpenCV."""
import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
import torch
from torch import nn

from frayxel.gpu import D3D11
from .risk import features, squared, tile_sums


def frames(root):
    for group in ("games", "maze", "maze120", "synthetic"):
        files = sorted((root / group).glob("*.npz"))
        if not files:
            raise ValueError(f"Empty training partition {group}")
        for path in files:
            with np.load(path) as data:
                yield data["rgb"]


def train(x, y, steps, masks=None):
    torch.set_num_threads(3)
    torch.manual_seed(480)
    flat = x.reshape(-1, x.shape[-1])
    center = flat.mean(0, dtype=np.float64).astype("f")
    scale = flat.std(0, dtype=np.float64).astype("f").clip(.001)
    X = torch.from_numpy((x - center) / scale)
    Y = torch.from_numpy(y.astype("f"))
    net = nn.Sequential(nn.Linear(x.shape[-1], 24), nn.ReLU(),
                        nn.Linear(24, 16), nn.ReLU(), nn.Linear(16, 1))
    opt = torch.optim.AdamW(net.parameters(), lr=.004)
    for i in range(steps):
        if i == steps * 3 // 4:
            opt.param_groups[0]["lr"] = .001
        ids = torch.randint(len(X), (1024,))
        output = net(X[ids]).squeeze(-1)
        target = Y[ids]
        if masks is None:
            loss = (output - target).square().mean()
        else:
            logits = output.masked_fill(~masks[ids], -torch.inf)
            t = torch.softmax(torch.nn.functional.pad(logits, (0, 1)), 1)[:, :4]
            # Gram matrix of four endpoint deltas and the baseline residual.
            v = torch.nn.functional.pad(t, (0, 1), value=1)
            loss = (v[:, :, None] * target * v[:, None, :]).sum((1, 2)).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        if i % 400 == 0:
            print(i, loss.item(), flush=True)
    weights = dict(center=center, scale=scale)
    for i, layer in enumerate(net[::2]):
        weights[f"w{i}"] = layer.weight.detach().numpy().T.copy()
        weights[f"b{i}"] = layer.bias.detach().numpy()
    return weights


def fit_risk(root, dest):
    X, Y = [], []
    with D3D11(luma8=True) as gpu:
        print(gpu.adapter, flush=True)
        for i, (a, y, b) in enumerate(frames(root)):
            base = gpu.interpolate(a, b, flow_only=True)
            x, area = features(a, b, base)
            X.append(x.reshape(-1, x.shape[-1]))
            Y.append(np.log1p(tile_sums(squared(base, y)) / (3 * area)).ravel())
            if i % 50 == 0:
                print(i, flush=True)
    x, y = np.concatenate(X), np.concatenate(Y)
    print(len(X), x.shape, flush=True)
    np.savez(dest, **train(x, y, 2000))


def fit_gate(root, risk_path, dest):
    from .sparse import gather, propose

    inputs, grams, masks = [], [], []
    with np.load(risk_path) as weights:
        risk = dict(weights)
    with D3D11(luma8=True) as gpu:
        for i, (a, y, b) in enumerate(frames(root)):
            base = gpu.interpolate(a, b, flow_only=True)
            data = propose(a, b, base, risk)
            residual = (data["old"] - gather(y, data["xy"])) * data["inside"][..., None]
            row = np.concatenate([data["delta"], residual[:, None]], axis=1)
            row = row.reshape(len(row), 5, 48) / 255
            valid = data["valid"].any(1)
            inputs.append(data["inputs"][valid])
            masks.append(data["valid"][valid])
            grams.append(row[valid] @ row[valid].transpose(0, 2, 1))
            if i % 25 == 0:
                print(i, data["count"], int(valid.sum()), flush=True)
    x = np.concatenate(inputs)
    print(len(inputs), x.shape, flush=True)
    if not len(x):
        raise ValueError("No supported motion hypotheses")
    np.savez(dest, **train(x, np.concatenate(grams), 2400, torch.from_numpy(np.concatenate(masks))))


if __name__ == "__main__":
    cv.setNumThreads(2)
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    fit_risk(args.root, args.output / "risk.npz")
    fit_gate(args.root, args.output / "risk.npz", args.output / "gate.npz")
