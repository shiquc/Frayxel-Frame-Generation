"""Run the experimental CPU midpoint model on two 8-bit RGB images."""
import argparse

import numpy as np
import torch

from frayxel.core import validate
from frayxel.data import read_rgb, write_rgb
from .model import Midpoint


def load_network(path):
    net = Midpoint()
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return net.eval()


@torch.inference_mode()
def interpolate(net, a, b):
    validate(a, b)
    if np.array_equal(a, b):
        return a.copy()
    pair = torch.from_numpy(np.stack((a, b))).permute(0, 3, 1, 2).float().div_(255)
    mid = net(pair[:1], pair[1:])
    if not torch.isfinite(mid).all():
        raise ValueError("Non-finite prediction")
    return mid[0].permute(1, 2, 0).mul(255).round().clamp_(0, 255).byte().contiguous().numpy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights")
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("output")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    write_rgb(args.output, interpolate(load_network(args.weights), read_rgb(args.a), read_rgb(args.b)))
