"""Small time-symmetric detail correction on top of the dev42 RGB midpoint."""
import argparse

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from frayxel.core import validate
from frayxel.data import read_rgb, write_rgb
from frayxel.gpu import D3D11


class Student(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = nn.Sequential(
            nn.PixelUnshuffle(2),
            nn.Conv2d(12, 16, 3, padding=1), nn.LeakyReLU(.1),
            nn.Conv2d(16, 16, 3, padding=1), nn.LeakyReLU(.1),
            nn.Conv2d(16, 8, 1), nn.PixelShuffle(2))
        nn.init.zeros_(self.layers[-2].weight)
        nn.init.zeros_(self.layers[-2].bias)

    def forward(self, a, b, flow):
        h, w = flow.shape[-2:]
        delta = (a+b)*.5-flow
        change = (a-b).abs().mean(1, keepdim=True)
        features = torch.cat((flow.mean(1, keepdim=True)-.5, 4*delta.mean(1, keepdim=True),
                              2*change), dim=1)
        features = F.pad(features, (0, w % 2, 0, h % 2), mode="replicate")
        detail, blend = self.layers(features)[:, :, :h, :w].tanh().chunk(2, 1)
        # Permit mid-gray corrections on moving edges without modifying uniform static areas.
        moving = (F.max_pool2d(change, 5, 1, 2)*16).clamp(0, 1)
        locked = (torch.minimum(a, b).amin(1, keepdim=True) >= 217/255) & (
            (a-b).abs().amax(1, keepdim=True) < 32/255)
        corrected = flow + moving*(.125*detail + .5*blend*delta)
        return torch.where(locked, flow, corrected).clamp(0, 1)


def load(path):
    model = Student()
    model.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
    return model.eval()


@torch.inference_mode()
def predict(model, a, b, flow):
    validate(a, b)
    validate(a, flow)
    if np.array_equal(a, b):
        return a.copy()
    frames = torch.from_numpy(np.stack((a, b, flow))).permute(0, 3, 1, 2).float().div_(255)
    result = model(*frames.chunk(3))
    if not torch.isfinite(result).all():
        raise ValueError("Non-finite network output")
    return result[0].permute(1, 2, 0).mul(255).round().byte().contiguous().numpy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights")
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("output")
    args = parser.parse_args()
    torch.set_num_threads(4)
    a, b = read_rgb(args.a), read_rgb(args.b)
    with D3D11(luma8=True) as gpu:
        flow = gpu.interpolate(a, b, flow_only=True)
    write_rgb(args.output, predict(load(args.weights), a, b, flow))
