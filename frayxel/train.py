"""Sample pixels per triplet, optimize the fusion network, resume at epoch boundaries."""

import hashlib
import io
import json
from pathlib import Path

import numpy as np

from .core import tiles
from .data import triplets
from .model import (SCHEMA, SHAPES, _parse_model, atomic_write, difference_gradients,
                    gradients, initialize, save_model)


def _hash_triplet(digest, name, a, mid, b):
    digest.update(name.encode())
    digest.update(str(a.shape).encode())
    for frame in (a, mid, b):
        digest.update(frame.tobytes())


def sampled_pairs(root, seed, gpu=None):
    digest = hashlib.sha256()
    rng = np.random.default_rng(seed)
    for name, a, mid, b in triplets(root):
        _hash_triplet(digest, name, a, mid, b)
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


def _at_indices(a, b, indices, gpu):
    if gpu is not None:
        return gpu.samples(a, b, indices)
    width = a.shape[1]
    features = np.empty((len(indices), 2, 8), np.float32)
    colors = np.empty((len(indices), 3, 3), np.float32)
    for rows, f, c in tiles(a, b):
        selected = (indices >= rows.start * width) & (indices < rows.stop * width)
        local = indices[selected] - rows.start * width
        features[selected], colors[selected] = f[local], c[local]
    return features, colors


def _spatial_indices(mid, rng):
    """Draw adjacent pixel pairs, with extra examples across reference edges."""
    h, w = mid.shape[:2]
    horizontal = h * (w - 1)
    count = horizontal + (h - 1) * w
    # Enumerate each right/down link once, without building full-frame index arrays.
    links = rng.choice(count, min(count, 8192), replace=False)
    right = links < horizontal
    start = np.where(right, links + links // (w - 1), links - horizontal)
    end = start + np.where(right, 1, w)
    rgb = mid.reshape(-1, 3)
    contrast = np.abs(rgb[start].astype(np.int16) - rgb[end]).max(axis=1)
    # The remaining links are already shuffled. Do not duplicate uniform samples.
    extra = np.flatnonzero(contrast[512:] > 15)[:512] + 512
    selected = np.concatenate((np.arange(min(512, len(links))), extra))
    return np.stack((start[selected], end[selected]), axis=1)


def spatial_samples(root, seed, gpu=None):
    """Sample horizontal and vertical colour differences within each training frame."""
    rng = np.random.default_rng(seed)
    digest = hashlib.sha256()
    samples = []
    for name, a, mid, b in triplets(root):
        _hash_triplet(digest, name, a, mid, b)
        idx = _spatial_indices(mid, rng)
        features, colors = _at_indices(a, b, idx.ravel(), gpu)
        targets = mid.reshape(-1, 3)[idx].astype(np.float32) / 255
        samples.append((features.reshape(-1, 2, 2, 8), colors.reshape(-1, 2, 3, 3), targets))
    return tuple(np.concatenate(group) for group in zip(*samples)), digest.hexdigest()


def temporal_samples(root, seed, gpu=None):
    """Pair only consecutive numbered midpoints with a shared original frame."""
    rng = np.random.default_rng(seed)
    digest = hashlib.sha256()
    previous = None
    samples = []
    for name, a, mid, b in triplets(root):
        path = Path(name)
        if not path.name.isdecimal() or path.parent == Path("."):
            raise ValueError("Temporal data requires shot folders with numbered midpoints")
        index = int(path.name)
        _hash_triplet(digest, name, a, mid, b)
        same_shot = previous is not None and path.parent == previous[0]
        if same_shot and index <= previous[1]:
            raise ValueError("Use increasing, zero-padded temporal frame numbers")
        if same_shot and index == previous[1] + 2:
            left, truth, shared = previous[2:]
            if not np.array_equal(shared, a):
                raise ValueError(f"Temporal pair does not share an input frame at {name}")
            pixels = a.shape[0] * a.shape[1]
            idx = rng.choice(pixels, min(512, pixels), replace=False)
            moving = np.flatnonzero(np.max(np.abs(truth.astype(np.int16) - mid), axis=2) > 15)
            if moving.size:
                idx = np.concatenate((idx, rng.choice(moving, min(512, moving.size), replace=False)))
            first = _at_indices(left, a, idx, gpu)
            second = _at_indices(a, b, idx, gpu)
            targets = [im.reshape(-1, 3)[idx].astype(np.float32) / 255 for im in (truth, mid)]
            pairs = zip((*first, targets[0]), (*second, targets[1]))
            samples.append(tuple(np.stack(pair, axis=1) for pair in pairs))
        previous = (path.parent, index, a, mid, b)
    if not samples:
        raise ValueError("No consecutive temporal pairs in training data")
    return tuple(np.concatenate(group) for group in zip(*samples)), digest.hexdigest(), len(samples)


def adam(params, first, second, grads, step, learning_rate=0.005):
    for key, grad in grads.items():
        first[key] *= 0.9
        first[key] += 0.1 * grad
        second[key] *= 0.999
        second[key] += 0.001 * grad ** 2
        mean = first[key] / (1 - 0.9 ** step)
        variance = second[key] / (1 - 0.999 ** step)
        params[key] -= learning_rate * mean / (np.sqrt(variance) + 1e-8)


def checkpoint(path, groups, metadata):
    arrays = {f"{prefix}_{k}": v for prefix, group in groups.items() for k, v in group.items()}
    buffer = io.BytesIO()
    np.savez(buffer, metadata=json.dumps(metadata), **arrays)
    atomic_write(path, buffer.getvalue())


def _training_root(root):
    root = Path(root).resolve()
    # Reject held-out paths and recursive loads of the entire prepared dataset.
    marker = "frayxel-sequences.lock.json"
    for parent in root.parents:
        if (parent / marker).is_file() and not root.is_relative_to(parent / "train"):
            raise ValueError("Only the train split can be used for training")
    if any(root.rglob(marker)):
        raise ValueError("Select the train split instead of its parent directory")
    return root


def train(root, out, epochs, seed, resume, gpu=None, squared_weight=None, flow_weight=None,
          temporal_dir=None, temporal_weight=None, *, init_model=None, learning_rate=None,
          pair_weight=None, spatial_weight=None):
    root = _training_root(root)
    if temporal_dir is not None:
        temporal_dir = _training_root(temporal_dir)
    out = Path(out)
    state_path = out / "checkpoint.npz"
    model_path = out / "model.json"
    if not resume and (state_path.exists() or model_path.exists()):
        raise ValueError("Output exists. Choose a new --out directory or pass --resume.")
    init_hash = None
    if init_model is not None:
        if resume:
            raise ValueError("Use --init-model only for a new run")
        data = Path(init_model).read_bytes()
        params = _parse_model(data)
        init_hash = hashlib.sha256(data).hexdigest()
    else:
        params = initialize(seed)
    first = {k: np.zeros_like(v) for k, v in params.items()}
    second = {k: np.zeros_like(v) for k, v in params.items()}
    groups = {"model": params, "first": first, "second": second}
    start, step = 0, 0
    expected_hash = None
    if gpu is not None and gpu.custom_shader:
        raise ValueError("Custom comparison shaders cannot produce training checkpoints")
    if gpu is not None and (getattr(gpu, "luma8", False) or getattr(gpu, "luma_mixed", False)):
        raise ValueError("Reduced luminance precision is inference-only. Use default precision for training")
    backend = "d3d11-block-v5-ring24px" if gpu is not None else "dis"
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
            saved_pair = metadata.get("pair_weight", 0.0)
            if pair_weight is not None and pair_weight != saved_pair:
                raise ValueError("Resume with the original pair weight or start a new run")
            pair_weight = saved_pair
            saved_spatial = metadata.get("spatial_weight", 0.0)
            if spatial_weight is not None and spatial_weight != saved_spatial:
                raise ValueError("Resume with the original spatial weight or start a new run")
            spatial_weight = saved_spatial
            saved_temporal = metadata.get("temporal_weight", 0.0)
            if temporal_weight is not None and temporal_weight != saved_temporal:
                raise ValueError("Resume with the original temporal weight or start a new run")
            temporal_weight = saved_temporal
            init_hash = metadata.get("init_sha256")
            saved_rate = metadata.get("learning_rate", 0.005)
            if learning_rate is not None and learning_rate != saved_rate:
                raise ValueError("Resume with the original learning rate or start a new run")
            learning_rate = saved_rate
            seed = metadata["seed"]
            start, step = metadata["epochs"], metadata["step"]
            expected_hash = metadata["dataset_sha256"]
            for prefix, group in groups.items():
                for key, shape in SHAPES.items():
                    arr = saved[f"{prefix}_{key}"]
                    if arr.shape != shape or arr.dtype != np.float32 or not np.isfinite(arr).all():
                        raise ValueError("Invalid checkpoint tensor")
                    group[key] = arr
    if learning_rate is None:
        learning_rate = 0.005
    if not np.isfinite(learning_rate) or not 0 < learning_rate <= float(np.finfo(np.float32).max):
        raise ValueError("Learning rate must be finite and positive")
    if np.float32(learning_rate) == 0:
        raise ValueError("Learning rate underflows float32")
    if squared_weight is None:
        squared_weight = 0.0
    if not np.isfinite(squared_weight) or squared_weight < 0:
        raise ValueError("Squared weight must be finite and nonnegative")
    if flow_weight is None:
        flow_weight = 0.0
    if not np.isfinite(flow_weight) or flow_weight < 0:
        raise ValueError("Flow weight must be finite and nonnegative")
    if pair_weight is None:
        pair_weight = 0.0
    if not np.isfinite(pair_weight) or pair_weight < 0:
        raise ValueError("Pair weight must be finite and nonnegative")
    if spatial_weight is None:
        spatial_weight = 0.0
    if not np.isfinite(spatial_weight) or spatial_weight < 0:
        raise ValueError("Spatial weight must be finite and nonnegative")
    if temporal_weight is None:
        temporal_weight = 0.0
    if not np.isfinite(temporal_weight) or temporal_weight < 0:
        raise ValueError("Temporal weight must be finite and nonnegative")
    if bool(temporal_weight) != (temporal_dir is not None):
        raise ValueError("Use --temporal-dir with a positive --temporal-weight")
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
    differences = []
    if temporal_weight:
        temporal, temporal_hash, links = temporal_samples(temporal_dir, seed, gpu)
        if resume and metadata.get("temporal_sha256") != temporal_hash:
            raise ValueError("Temporal training data changed. Use the original sequences.")
        print(f"{links} temporal links, {len(temporal[0])} sampled pixel pairs", flush=True)
        differences.append((temporal_weight, temporal))
    if spatial_weight:
        spatial, spatial_hash = spatial_samples(root, seed, gpu)
        if spatial_hash != fingerprint:
            raise ValueError("Training data changed during spatial sampling")
        print(f"{len(spatial[0])} spatial pixel pairs", flush=True)
        differences.append((spatial_weight, spatial))
    for epoch in range(start, epochs):
        rng = np.random.default_rng(seed + epoch)
        order = rng.permutation(len(targets))
        total_loss = 0.0
        for offset in range(0, len(order), 1024):
            idx = order[offset:offset + 1024]
            loss, grads = gradients(features[idx], colors[idx], targets[idx], params,
                                    squared_weight, flow_weight, pair_weight=pair_weight)
            for weight, pairs in differences:
                # Keep both ends of each link together as the optimizer shuffles pixels.
                j = rng.integers(len(pairs[0]), size=256)
                term, extra = difference_gradients(*(part[j] for part in pairs), params)
                loss += weight * term
                for key in grads:
                    grads[key] += weight * extra[key]
            if not np.isfinite(loss):
                raise FloatingPointError("Non-finite loss")
            step += 1
            with np.errstate(over="raise", invalid="raise"):
                adam(params, first, second, grads, step, learning_rate)
            total_loss += loss * len(idx)
        metadata = {"schema": SCHEMA, "backend": backend, "seed": seed, "epochs": epoch + 1, "step": step,
                    "triplets": triplet_count, "dataset_sha256": fingerprint}
        metadata["learning_rate"] = learning_rate
        if init_hash:
            metadata["init_sha256"] = init_hash
        if squared_weight:
            metadata["squared_weight"] = squared_weight
        if flow_weight:
            metadata["flow_weight"] = flow_weight
        if pair_weight:
            metadata["pair_weight"] = pair_weight
        if spatial_weight:
            metadata.update(spatial_weight=spatial_weight, spatial_pairs=len(spatial[0]))
        if temporal_weight:
            metadata.update(temporal_weight=temporal_weight, temporal_sha256=temporal_hash,
                            temporal_links=links)
        checkpoint(state_path, groups, metadata)
        save_model(model_path, params, metadata)
        print(f"epoch {epoch + 1}/{epochs} loss={total_loss / len(order):.6f}", flush=True)
    if start == epochs:
        save_model(model_path, params, metadata)
