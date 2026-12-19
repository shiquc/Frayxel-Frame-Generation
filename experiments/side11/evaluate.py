"""Evaluate all shader variants on identical frame pairs and moving edge masks."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.motion10.dense import followup
from experiments.motion10.evaluate import gain_db
from frayxel.batch_benchmark import windows
from frayxel.batch_sequence import stream
from frayxel.model import atomic_write
from frayxel.sequences import masked_l1
from .bench import variants


def batches(root, mode):
    if mode == "sequence":
        for shot in sorted(p for p in root.glob("*/*") if p.is_dir()):
            current = []
            for item in stream(shot):
                current.append(item)
                if len(current) == 5:
                    yield f"{shot.relative_to(root).as_posix()}/{current[0][0]}", current
                    current = [item]
    else:
        pairs = followup(root) if mode == "followup" else windows(root, 3)
        for name, images in pairs:
            yield name, window(images)


def score(batch, predictions):
    zero = np.zeros_like(batch[0][1], dtype=np.int16)
    prev = zero
    sse = changes = pixels = 0
    for i, (_, truth, mask) in enumerate(batch[1:]):
        err = cv2.subtract(predictions[i], truth, dtype=cv2.CV_16S) if i < 3 else zero
        if i < 3:
            sse += round(cv2.norm(err, cv2.NORM_L2SQR))
        changes += int(masked_l1(err, prev, mask))
        pixels += cv2.countNonZero(mask)
        prev = err
    return sse, changes, pixels


def evaluate(gpus, root, mode, by_phase=False):
    output = io.StringIO()
    writer = csv.writer(output)
    columns = ["case", "method", "sse", "edge", "pixels"]
    if by_phase:
        columns.extend(["sse_1", "sse_2", "sse_3"])
    writer.writerow(columns)
    for i, (name, batch) in enumerate(batches(root, mode)):
        for method, gpu in gpus.items():
            predictions = gpu.interpolate_batch(batch[0][1], batch[-1][1], 4)
            row = [name, method, *score(batch, predictions)]
            if by_phase:
                row.extend(round(cv2.norm(image, ref, cv2.NORM_L2SQR))
                           for image, (_, ref, _) in zip(predictions, batch[1:4]))
            writer.writerow(row)
        if (i+1) % 50 == 0:
            print(i+1, name, flush=True)
    return output.getvalue()


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    if not rows:
        raise ValueError("No complete windows")
    for name in dict.fromkeys(r["method"] for r in rows):
        part = [r for r in rows if r["method"] == name]
        errors = np.array([int(r["sse"]) for r in part], dtype=np.int64)
        if name == "base":
            reference = errors
        db = gain_db(reference.sum(), errors.sum())
        edge = sum(int(r["edge"]) for r in part)/max(1, 3*sum(int(r["pixels"]) for r in part))
        print(name, f"{db:+.6f} dB, edge {edge:.6f}",
              f"{sum(errors<reference)}/{sum(errors>reference)}/{sum(errors==reference)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--names", nargs="+", default=["base", "rule", "ml", "bias"])
    parser.add_argument("--mode", choices=("quick", "followup", "sequence"), default="quick")
    parser.add_argument("--by-phase", action="store_true")
    args = parser.parse_args()
    if args.names[0] != "base":
        parser.error("List base first")
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, args.names) as gpus:
        print(gpus["base"].adapter, flush=True)
        data = evaluate(gpus, args.shots, args.mode, args.by_phase)
    report(data)
    label = "-".join(args.names)
    atomic_write(args.folder / f"{args.mode}-{args.adapter}-{label}.csv", data.encode())
