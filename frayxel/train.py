"""Sample pixels per triplet, optimize the fusion network, resume at epoch boundaries."""

import hashlib
import io
import json
from pathlib import Path

import numpy as np

from .core import tiles
from .data import triplets
from .model import SCHEMA, SHAPES, atomic_write, gradients, initialize, save_model


def sampled_pairs(root, seed, gpu=None):
    digest = hashlib.sha256()
    rng = np.random.default_rng(seed)
    for name, a, mid, b in triplets(root):
        digest.update(name.encode())
        digest.update(str(a.shape).encode())
        for frame in (a, mid, b):
            digest.update(frame.tobytes())
        if gpu is not None:
            # Draw coordinates before computing flow. Only the selected shader
            # records cross the GPU/CPU boundary, never a full feature tensor.
            pixels = a.shape[0] * a.shape[1]
            changes = np.max(np.abs(a.astype(np.int16) - b), axis=2)
            moving = np.flatnonzero(changes > 0.06 * 255)
            indices = rng.choice(pixels, min(1024, pixels), replace=False)
            if len(moving):
                extra = rng.choice(moving, min(1024, len(moving)), replace=False)
                indices = np.concatenate((indices, extra))
            features, colors = gpu.samples(a, b, indices)
            target = mid.reshape(-1, 3)[indices].astype(np.float32) / 255
            yield (features, colors, target), digest.hexdigest()
            continue
        # Uniform samples plus extra moving pixels. Only sampled pixels survive each tile.
        selected = []
        for section, features, colors in tiles(a, b):
            truth = mid[section].reshape(-1, 3).astype(np.float32) / 255
            moving = np.flatnonzero(features[:, 0, 6] > 0.06)
            count = min(len(features), int(1024 * len(features) / a.shape[0] / a.shape[1]) + 1)
            indices = rng.choice(len(features), count, replace=False)
            if len(moving):
                indices = np.concatenate((indices, rng.choice(moving, min(len(moving), count), replace=False)))
            selected.append((features[indices], colors[indices], truth[indices]))
        yield tuple(np.concatenate(items) for items in zip(*selected)), digest.hexdigest()


def adam(params, first, second, grads, step):
    for key, grad in grads.items():
        first[key] *= 0.9
        first[key] += 0.1 * grad
        second[key] *= 0.999
        second[key] += 0.001 * grad ** 2
        mean = first[key] / (1 - 0.9 ** step)
        variance = second[key] / (1 - 0.999 ** step)
        params[key] -= 0.005 * mean / (np.sqrt(variance) + 1e-8)


def checkpoint(path, groups, metadata):
    arrays = {f"{prefix}_{k}": v for prefix, group in groups.items() for k, v in group.items()}
    buffer = io.BytesIO()
    np.savez(buffer, metadata=json.dumps(metadata), **arrays)
    atomic_write(path, buffer.getvalue())


def train(root, out, epochs, seed, resume, gpu=None, squared_weight=None, flow_weight=None):
    root = Path(root).resolve()
    # Reject held-out paths and recursive loads of the entire prepared dataset.
    marker = "frayxel-sequences.lock.json"
    for parent in root.parents:
        if (parent / marker).is_file() and not root.is_relative_to(parent / "train"):
            raise ValueError("Only the train split can be used for training")
    if any(root.rglob(marker)):
        raise ValueError("Select the train split instead of its parent directory")
    out = Path(out)
    state_path = out / "checkpoint.npz"
    model_path = out / "model.json"
    if not resume and (state_path.exists() or model_path.exists()):
        raise ValueError("Output exists. Choose a new --out directory or pass --resume.")
    params = initialize(seed)
    first = {k: np.zeros_like(v) for k, v in params.items()}
    second = {k: np.zeros_like(v) for k, v in params.items()}
    groups = {"model": params, "first": first, "second": second}
    start, step = 0, 0
    expected_hash = None
    if gpu is not None and gpu.custom_shader:
        raise ValueError("Custom comparison shaders cannot produce training checkpoints")
    backend = "d3d11-block-v5-axial4" if gpu is not None else "dis"
    if resume:
        with np.load(state_path, allow_pickle=False) as saved:
            metadata = json.loads(saved["metadata"].item())
            if metadata["schema"] != SCHEMA:
                raise ValueError("Incompatible training checkpoint")
            if metadata.get("backend", "dis") != backend:
                raise ValueError("Resume with the original training backend or start a new run")
            saved_weight = metadata.get("squared_weight", 0.0)
            if squared_weight is not None and squared_weight != saved_weight:
                raise ValueError("Resume with the original squared weight or start a new run")
            squared_weight = saved_weight
            saved_flow = metadata.get("flow_weight", 0.0)
            if flow_weight is not None and flow_weight != saved_flow:
                raise ValueError("Resume with the original flow weight or start a new run")
            flow_weight = saved_flow
            seed = metadata["seed"]
            start, step = metadata["epochs"], metadata["step"]
            expected_hash = metadata["dataset_sha256"]
            for prefix, group in groups.items():
                for key, shape in SHAPES.items():
                    arr = saved[f"{prefix}_{key}"]
                    if arr.shape != shape or arr.dtype != np.float32 or not np.isfinite(arr).all():
                        raise ValueError("Invalid checkpoint tensor")
                    group[key] = arr
    if squared_weight is None:
        squared_weight = 0.0
    if not np.isfinite(squared_weight) or squared_weight < 0:
        raise ValueError("Squared weight must be finite and nonnegative")
    if flow_weight is None:
        flow_weight = 0.0
    if not np.isfinite(flow_weight) or flow_weight < 0:
        raise ValueError("Flow weight must be finite and nonnegative")
    if epochs < start:
        raise ValueError("--epochs is the total epoch count, including completed epochs")
    samples = []
    for sample, fingerprint in sampled_pairs(root, seed, gpu):
        samples.append(sample)
    if expected_hash and expected_hash != fingerprint:
        raise ValueError("Training data changed. Use the same triplets or start a new run.")
    features, colors, targets = [np.concatenate(parts) for parts in zip(*samples)]
    print(f"{len(samples)} triplets, {len(targets)} sampled pixels", flush=True)
    triplet_count = len(samples)
    del samples
    for epoch in range(start, epochs):
        order = np.random.default_rng(seed + epoch).permutation(len(targets))
        total_loss = 0.0
        for offset in range(0, len(order), 1024):
            idx = order[offset:offset + 1024]
            loss, grads = gradients(features[idx], colors[idx], targets[idx], params,
                                    squared_weight, flow_weight)
            if not np.isfinite(loss):
                raise FloatingPointError("Non-finite loss")
            step += 1
            adam(params, first, second, grads, step)
            total_loss += loss * len(idx)
        metadata = {"schema": SCHEMA, "backend": backend, "seed": seed, "epochs": epoch + 1, "step": step,
                    "triplets": triplet_count, "dataset_sha256": fingerprint}
        if squared_weight:
            metadata["squared_weight"] = squared_weight
        if flow_weight:
            metadata["flow_weight"] = flow_weight
        checkpoint(state_path, groups, metadata)
        save_model(model_path, params, metadata)
        print(f"epoch {epoch + 1}/{epochs} loss={total_loss / len(order):.6f}", flush=True)
    if start == epochs:
        save_model(model_path, params, metadata)
