"""Cache authorized training triplets and sparse motion from the dev42 shader."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import tempfile

import numpy as np

from frayxel.data import triplets
from frayxel.gpu import D3D11
import frayxel.gpu


@contextmanager
def probe():
    source = Path(frayxel.gpu.__file__).with_name("midpoint.hlsl")
    with tempfile.TemporaryDirectory() as temp:
        shader = Path(temp) / "probe.hlsl"
        shader.write_bytes(b"#define FX_PROBE_BLEND 1\n" + source.read_bytes())
        with D3D11(shader=shader, luma8=True) as gpu:
            yield gpu


def samples(gpu, a, b, grid):
    # One native probe call accepts at most 65,536 pixel indices.
    chunks = np.array_split(grid.ravel(), (grid.size + 65535) // 65536)
    probes = [gpu.samples(a, b, ids) for ids in chunks]
    features, colors = (np.concatenate(parts) for parts in zip(*probes))
    # The shader stores the opposite endpoint minus p. Negate for source minus p.
    offsets = -features[:, :, 6:8].reshape(*grid.shape, 4)
    return offsets, colors[:, :2]


def teacher_field(gpu, a, target, b):
    h, w = a.shape[:2]
    grid = np.arange(2, h, 4)[:, None] * w + np.arange(2, w, 4)
    offsets, colors = samples(gpu, a, b, grid)
    error = np.abs(colors * 255 - target.reshape(-1, 3)[grid.ravel(), None]).mean(2)
    weights = (1 / (1 + error / 10)).reshape(*grid.shape, 2)
    return np.concatenate([offsets, weights], -1).astype(np.float16)


def prepare(root, out):
    out.mkdir(parents=True, exist_ok=False)
    with probe() as gpu:
        for group in ("games", "maze", "maze120", "synthetic"):
            folder = out / group
            folder.mkdir()
            for i, (key, a, target, b) in enumerate(triplets(root / group)):
                if min(a.shape[:2]) < 96:
                    raise ValueError(f"{group}/{key} is smaller than the training crop")
                field = teacher_field(gpu, a, target, b)
                np.savez(folder / f"{i:03d}.npz", rgb=np.stack([a, target, b]), field=field, key=key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    prepare(**vars(parser.parse_args()))
