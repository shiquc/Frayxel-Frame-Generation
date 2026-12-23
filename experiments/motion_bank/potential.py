"""Offline upper bounds for choosing from a fixed menu. Never feed truth to the GPU."""
import csv
import ctypes as ct
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.motion_regions.check import ROOT, endpoints, hd, rgba, variants, samples


def read_bank(gpu, shape):
    h, w = [(v+3)//4 for v in shape[:2]]
    data = np.empty((h, w, 4), np.float16)
    read = gpu.lib.fxReadBankGrid
    read.argtypes = [ct.c_void_p, ct.c_uint, ct.c_uint, ct.c_uint, ct.c_void_p, ct.c_size_t]
    read.restype = ct.c_int
    if read(gpu.handle, 0, w, h, data.ctypes.data, data.nbytes):
        raise RuntimeError(gpu.lib.fxLastError())
    return data.astype(np.float32)


def energy(rgb, ref):
    diff = cv2.absdiff(rgb, ref).astype(np.int32)
    return (diff*diff).sum(axis=2, dtype=np.int32)


def blocks(e, side):
    if side == 1:
        return e
    return np.add.reduceat(np.add.reduceat(e, np.arange(0, len(e), side), axis=0),
                           np.arange(0, e.shape[1], side), axis=1)


def trial(v, coords, seq, j, ref, baseline):
    h, w = ref.shape[:2]
    d = v.repeat(4, axis=0).repeat(4, axis=1)[:h,:w]
    t = np.float32(j/(len(seq)-1))
    u, z = coords-t*d, coords+(1-t)*d
    valid = ((np.minimum(u,z) >= 0) & (np.maximum(u,z) <= np.array([w-1,h-1],np.float32))).all(2)
    x = cv2.remap(seq[0], u, None, cv2.INTER_LINEAR)
    y = cv2.remap(seq[-1], z, None, cv2.INTER_LINEAR)
    rgb = cv2.addWeighted(x, float(1-t), y, float(t), 0)
    return np.where(valid, energy(rgb, ref), baseline)


def cases(tmp):
    for clip, start, seq, timed in hd(tmp):
        if (len(seq) == 5 and start in (188, 240, 272)) or len(seq) == 4:
            yield "hd", clip, start, seq
    for clip, start, seq, timed in samples(tmp/"frayxel-game-library"):
        if timed:
            yield "main", clip, start, seq


def run(tmp, work):
    if ROOT in (work, *work.parents):
        raise ValueError(work)
    with variants(work, 1, ("base", "single", "layers"), False) as gpus, (work/"data/potential.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow("group clip start n frame side cells alternate_fwd alternate_rev base_sse primary_sse both_sse".split())
        for group, clip, start, seq in cases(tmp):
            a, b, out = endpoints(seq)
            n = len(seq)-1
            for name, gpu in gpus.items():
                rgba(gpu, a, b, n, out)
                if name == "base":
                    base = np.ascontiguousarray(out[..., :3])
                if name == "single":
                    control = flow_grid(gpu, a.shape, 0)
            grid = flow_grid(gpus["layers"], a.shape, 0)
            bank = read_bank(gpus["layers"], a.shape)
            if not np.isfinite(bank).all() or not np.array_equal(control, grid):
                raise ValueError(("check primary field", clip, start))
            counts = [int((bank[:,:,k:k+2] != grid[:,:,k:k+2]).any(2).sum()) for k in (0, 2)]
            coords = np.indices(a.shape[:2], np.float32)[::-1].transpose(1,2,0).copy()
            for j, ref in enumerate(seq[1:-1], 1):
                err = energy(base[j-1], ref)
                errors = [trial(v, coords, seq, j, ref, err)
                          for g in (grid, bank) for v in (g[:,:,:2], -g[:,:,2:])]
                for side in (1,4,8):
                    candidates = [blocks(e, side) for e in [err, *errors]]
                    best = np.minimum.reduce(candidates[:3])
                    both = np.minimum.reduce([best, *candidates[3:]])
                    writer.writerow([group, clip, start, n, start+j, side, grid.size//4,
                                     *counts, int(err.sum()), int(best.sum()), int(both.sum())])
            print(group, clip, start, counts, flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:3]))
