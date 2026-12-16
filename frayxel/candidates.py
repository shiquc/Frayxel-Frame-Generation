"""Offline GPU diagnostic for the error floor of per-pixel convex RGB fusion."""

import argparse
import csv
import io
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from .data import triplets
from .model import GPU_MODEL, atomic_write, load_model, predict


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def minimum_squared_error(colors, target, masked):
    """Distance squared from each target RGB point to the available color triangle."""
    points = np.asarray(colors, dtype=np.float64).copy()
    # Collapse unavailable vertices onto the always-valid unwarped mean.
    points[:, :2] = np.where(masked[:, :, None], points[:, 2:3], points[:, :2])
    a, b, c = points.transpose(1, 0, 2)
    u, v, w = b - a, c - a, target - a
    normal = np.cross(u, v)
    area2 = dot(normal, normal)
    x = dot(np.cross(w, v), normal)
    y = dot(np.cross(u, w), normal)
    inside = (area2 > 0) & (x >= 0) & (y >= 0) & (x + y <= area2)
    best = np.full(len(a), np.inf)
    best[inside] = dot(normal, w)[inside] ** 2 / area2[inside]
    # Also covers collinear colors, coincident endpoints and masked sources.
    for start, end in ((a, b), (b, c), (c, a)):
        edge, offset = end - start, target - start
        length2 = dot(edge, edge)
        t = np.divide(dot(offset, edge), length2, out=np.zeros_like(length2), where=length2 > 0)
        residual = offset - edge * np.clip(t, 0, 1)[:, None]
        best = np.minimum(best, dot(residual, residual))
    return best


def pair_gains(colors, weights, residual, masked):
    """SSE reductions from transferring weight between valid warps at fixed raw weight."""
    # Transferring t from B to A changes the prediction by t * (A - B).
    direction = colors[:, 0].astype(np.float64) - colors[:, 1]
    length = dot(direction, direction)
    slope = dot(residual, direction)
    optimal = np.divide(-slope, length, out=np.zeros_like(length), where=length > 0)
    left, right = weights[:, :2].astype(np.float64).T
    valid = ~masked.any(axis=1)

    def gain(t):
        return (-t * (2 * slope + t * length))[valid].sum()

    return gain(np.clip(optimal, -left, right)), gain((right - left) * 0.5)


def warp_misses(colors, target, masked):
    """Both valid warps miss the target by more than 24 RGB levels on average."""
    errors = np.abs(colors[:, :2] - target[:, None, :]).mean(axis=2)
    return (~masked).all(axis=1) & (errors > 24 / 255).all(axis=1)


def flow_comparison(features, colors, target, fusion_error):
    """Return flow SSE and its reduction by fusion across three motion bands."""
    flow = (colors[:, 0] + colors[:, 1]) * 0.5
    error = np.square(flow - target).sum(axis=1)
    # Feature 3 stores motion length / 16, capped at 4. Use the larger direction.
    bands = np.digitize(features[..., 3].max(axis=1), [0.5, 2.0])
    gains = np.bincount(bands, weights=error - fusion_error, minlength=3)
    return error.sum(), *gains


def fast_misses(features, colors, target, *, misses=None):
    """Select joint failures using the baseline displacement, before comparing shaders."""
    if misses is None:
        misses = warp_misses(colors, target, features[..., 7] > 0)
    return misses & (features[..., 3].max(axis=1) >= 2)


def miss_changes(old_misses, misses, old_masked, masked):
    """Count threshold crossings separately from changes in candidate validity."""
    old_valid = ~old_masked.any(axis=1)
    valid = ~masked.any(axis=1)
    comparable = old_valid & valid
    return (comparable.sum(), (comparable & old_misses & ~misses).sum(),
            (comparable & ~old_misses & misses).sum(),
            (old_misses & ~valid).sum(), (misses & ~old_valid).sum())


def trajectory_gains(features, old_error, error):
    """Partition the change in fusion SSE using only baseline trajectory residuals."""
    # Feature 2 measures the distance from the predicted midpoint to the output pixel.
    groups = (features[..., 2] > 1).sum(axis=1)
    groups[(features[..., 7] > 0).any(axis=1)] = 3
    return np.bincount(groups, weights=old_error - error, minlength=4)


def fast_cycle_errors(features, before, after):
    """Count fast samples and sum SSE where both baseline round trips disagree."""
    # Use final warp lengths (in units of 16 pixels), not the search priors.
    fast = features[..., 3].max(axis=1) > 24 / 16
    valid = (features[..., 7] == 0).all(axis=1)
    inconsistent = fast & valid & (features[..., 1] > 1).all(axis=1)
    return (fast.sum(), inconsistent.sum(), before[fast].sum(), before[inconsistent].sum(),
            after[inconsistent].sum())


def diagnose(root, gpu, model, output, samples=8192, seed=42, *, baseline=None):
    if not 1 <= samples <= 65536:
        raise ValueError("Choose 1 to 65536 samples per triplet")
    rng = np.random.default_rng(seed)
    rows = io.StringIO()
    writer = csv.writer(rows)
    extra = [] if baseline is None else [
        "baseline_fast_misses", "baseline_fast_miss_rmse", "fixed_fast_miss_rmse",
        "fixed_fast_miss_gain_pct", "both_valid_pixels", "resolved_misses", "new_misses",
        "misses_now_masked", "misses_now_unmasked",
        "gain_0_offtrack_pct", "gain_1_offtrack_pct", "gain_2_offtrack_pct", "gain_masked_pct"]
    cycle_columns = [] if baseline is None else [
        "baseline_over24_pixels", "baseline_cycle_fail_pixels", "cycle_fail_error_pct",
        "fixed_cycle_fail_gain_pct"]
    writer.writerow(["sample", "pixels", "fusion_rmse", "minimum_rmse", "floor_pct",
                     "both_miss_pixels", "both_miss_error_pct", "both_miss_floor_pct",
                     "flow_rmse", "gain_lt8_pct", "gain_8to32_pct", "gain_ge32_pct", *extra,
                     "pair_oracle_gain_pct", "pair_equal_gain_pct", *cycle_columns])
    total = np.zeros(12 if baseline is None else 30)

    def report(name, values):
        count, actual, floor, misses, missed_error, missed_floor, flow, *gains = values[:10]
        fixed = []
        cycle = []
        if baseline is not None:
            n, before, after, *changes = values[10:18]
            baseline_error, *parts = values[18:23]
            fast_count, failed_count, fast_sse, failed_sse, current_sse = values[23:-2]
            fixed = [int(n), *[f"{255 * np.sqrt(e/(3*n)):.5f}" if n else "" for e in (before, after)],
                     f"{100*(before-after)/before:.5f}" if before else "", *map(int, changes),
                     *[f"{100*x/baseline_error:.5f}" if baseline_error else "" for x in parts]]
            cycle = [int(fast_count), int(failed_count),
                     f"{100*failed_sse/fast_sse:.5f}" if fast_sse else "",
                     f"{100*(failed_sse-current_sse)/failed_sse:.5f}" if failed_sse else ""]
        writer.writerow([name, int(count), f"{255 * np.sqrt(actual/(3*count)):.5f}",
                         f"{255 * np.sqrt(floor/(3*count)):.5f}",
                         f"{100*floor/actual:.4f}" if actual else "",
                         int(misses), f"{100*missed_error/actual:.4f}" if actual else "",
                         f"{100*missed_floor/missed_error:.4f}" if missed_error else "",
                         f"{255 * np.sqrt(flow/(3*count)):.5f}",
                         *[f"{100*gain/flow:.5f}" if flow else "" for gain in gains], *fixed,
                         *[f"{100*x/actual:.5f}" if actual else "" for x in values[-2:]], *cycle])

    for name, a, mid, b in triplets(root):
        pixels = mid.size // 3
        indices = rng.choice(pixels, min(samples, pixels), replace=False)
        features, colors = gpu.samples(a, b, indices)
        target = mid.reshape(-1, 3)[indices].astype(np.float64) / 255
        rgb, weights, _ = predict(features, colors, model)
        masked = features[..., 7] > 0
        floor = minimum_squared_error(colors, target, masked)
        misses = warp_misses(colors, target, masked)
        error = np.square(rgb - target).sum(axis=1)
        values = (len(indices), error.sum(), floor.sum(), misses.sum(),
                  error[misses].sum(), floor[misses].sum(),
                  *flow_comparison(features, colors, target, error))
        if baseline is not None:
            old_features, old_colors = baseline.samples(a, b, indices)
            old_masked = old_features[..., 7] > 0
            old_misses = warp_misses(old_colors, target, old_masked)
            selected = fast_misses(old_features, old_colors, target, misses=old_misses)
            old_rgb = predict(old_features, old_colors, model)[0]
            old_error = np.square(old_rgb - target).sum(axis=1)
            before = old_error[selected].sum()
            values += (selected.sum(), before, error[selected].sum(),
                       *miss_changes(old_misses, misses, old_masked, masked),
                       old_error.sum(), *trajectory_gains(old_features, old_error, error),
                       *fast_cycle_errors(old_features, old_error, error))
        values += pair_gains(colors, weights, rgb - target, masked)
        total += values
        report(name, values)
    report("ALL", total)
    atomic_write(output, rows.getvalue().encode())
    print(rows.getvalue().splitlines()[-1])


def main():
    from .gpu import D3D11

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--model", type=Path, default=GPU_MODEL)
    parser.add_argument("--shader", type=Path)
    parser.add_argument("--baseline-shader", type=Path, help="compare motion and fusion at fixed baseline positions")
    parser.add_argument("--samples", type=int, default=8192)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    try:
        if args.csv.suffix.lower() != ".csv":
            raise ValueError("Use a .csv output path")
        with (D3D11(args.adapter, shader=args.shader) as gpu,
              (D3D11(args.adapter, shader=args.baseline_shader) if args.baseline_shader else nullcontext()) as old):
            diagnose(args.root, gpu, load_model(args.model), args.csv, args.samples, args.seed, baseline=old)
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
