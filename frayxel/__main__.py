"""Command line tools for data generation, training, inference and evaluation."""

import argparse
import csv
import io
import math
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .core import interpolate
from .data import make_dataset, read_rgb, triplets, write_rgb
from .model import DEFAULT_MODEL, GPU_MODEL, atomic_write, export_scaled, load_model
from .train import train


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def psnr(mse):
    return 10 * math.log10(255 ** 2 / mse) if mse else math.inf


def edge_error(target, result):
    """Sum absolute RGB error and count channels within 2 px of reference edges."""
    gray = cv2.cvtColor(target, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 60, 140)
    mask = cv2.dilate(edges, np.ones((5, 5), np.uint8))
    pixels = cv2.countNonZero(mask)
    error = cv2.absdiff(target, result)
    return int(error[mask != 0].sum()), 3 * pixels


def fusion_map(target, flow, result):
    """Teal where fusion lowers RGB MAE, orange where flow is better."""
    change = (cv2.absdiff(flow, target).mean(axis=2, dtype=np.float32)
              - cv2.absdiff(result, target).mean(axis=2, dtype=np.float32))
    shade = cv2.cvtColor(target, cv2.COLOR_RGB2GRAY).astype(np.float32) * 0.28
    strength = np.minimum(np.abs(change) / 12, 1)
    tint = np.where((change > 0)[..., None], np.array([38, 226, 185], np.float32),
                    np.array([255, 121, 63], np.float32))
    return np.rint(shade[..., None] * (1 - strength[..., None]) + tint * strength[..., None]).astype(np.uint8)


def excess_error(flow_squared, fusion_squared):
    """Sum positive per-pixel RGB SSE differences before pooling pixels."""
    delta = (fusion_squared - flow_squared).sum(axis=2)
    return np.maximum(delta, 0).sum(dtype=np.float64)


def evaluate(root, model, output, gpu=None, maps=None):
    csv_text = io.StringIO()
    writer = csv.writer(csv_text)
    methods = ("blend", "flow", "frayxel")
    headers = ["sample", "blend_db", "flow_db", "frayxel_db"]
    headers += ["wall_ms", "gpu_flow_ms", "gpu_fusion_ms"] if gpu else ["frayxel_cpu_ms"]
    headers += ["edge_pixels", "frayxel_edge_mae", "fusion_gain_db", "fusion_vs_flow", "fusion_excess_mse"]
    writer.writerow(headers)
    generate = gpu.interpolate if gpu else interpolate
    gpu_times = []
    errors = np.zeros(3, dtype=np.float64)
    count = 0
    edge_sum = edge_count = 0
    excess_sum = 0.0
    wins = ties = 0
    timings = []
    for name, a, target, b in triplets(root):
        blend = np.rint((a.astype(np.float32) + b) * .5).astype(np.uint8)
        flow = generate(a, b, flow_only=True)
        start = perf_counter()
        result = generate(a, b, model)
        elapsed = (perf_counter() - start) * 1000
        timings.append(elapsed)
        reference = target.astype(np.float32)
        squared = [np.sum((blend - reference) ** 2, dtype=np.float64)]
        flow_squared = (flow - reference) ** 2
        fusion_squared = (result - reference) ** 2
        squared.extend(a.sum(dtype=np.float64) for a in (flow_squared, fusion_squared))
        excess = excess_error(flow_squared, fusion_squared)
        excess_sum += excess
        del flow_squared, fusion_squared
        errors += squared
        count += target.size
        row = [name, *[f"{psnr(value / target.size):.4f}" for value in squared], f"{elapsed:.3f}"]
        if gpu:
            times = gpu.timing.flow_ms, gpu.timing.fusion_ms
            if min(times) >= 0:
                gpu_times.append(times)
                row.extend(f"{value:.4f}" for value in times)
            else:
                row.extend(["", ""])
        absolute, channels = edge_error(target, result)
        edge_sum += absolute
        edge_count += channels
        row.extend([channels // 3, f"{absolute / channels:.4f}" if channels else ""])
        gain = fusion_gain(squared[1], squared[2])
        if maps is not None:
            write_rgb(maps / name / "fusion.png", fusion_map(target, flow, result))
        wins += int(gain > 0)
        ties += int(gain == 0)
        row.extend([f"{gain:.5f}", "win" if gain > 0 else "loss" if gain < 0 else "tie"])
        row.append(f"{excess / target.size:.6f}")
        writer.writerow(row)
    for method, error in zip(methods, errors):
        print(f"{method}: {psnr(error / count):.3f} dB")
    print(f"Fusion vs flow {fusion_gain(errors[1], errors[2]):+.5f} dB, "
          f"{wins} wins, {ties} ties, {len(timings)-wins-ties} losses")
    print(f"Fusion excess MSE={excess_sum / count:.6f}")
    if edge_count:
        print(f"frayxel edge MAE={edge_sum / edge_count:.4f} pixels={edge_count // 3}")
    print(f"pairs={len(timings)} wall median={np.median(timings):.2f} ms "
          f"p95={np.percentile(timings, 95):.2f} ms")
    if gpu_times:
        total = np.sum(gpu_times, axis=1)
        print(f"GPU samples={len(total)} median={np.median(total):.3f} ms "
              f"p95={np.percentile(total, 95):.3f} ms")
    if output:
        atomic_write(output, csv_text.getvalue().encode("utf-8"))


def fusion_gain(flow_sse, fusion_sse):
    """PSNR difference for the same pixels, including exact reconstructions."""
    if flow_sse == fusion_sse:
        return 0.0
    if not flow_sse or not fusion_sse:
        return math.inf if flow_sse else -math.inf
    return 10 * math.log10(flow_sse / fusion_sse)


def main():
    parser = argparse.ArgumentParser(prog="python -m frayxel")
    commands = parser.add_subparsers(dest="command", required=True)
    scale = commands.add_parser("scale-model", help="export an inference model with scaled fusion scores")
    scale.add_argument("source", type=Path)
    scale.add_argument("output", type=Path)
    scale.add_argument("--scale", type=float, required=True)
    scale.add_argument("--motion-scale", type=float, default=1.0, help="multiply displacement feature")
    scale.add_argument("--score-bias", type=float, default=0.0, help="shift valid warp logits after scaling")
    demo = commands.add_parser("demo", help="create deterministic train/val triplets")
    demo.add_argument("directory", type=Path)
    demo.add_argument("--count", type=positive, default=100)
    demo.add_argument("--seed", type=int, default=42)
    fit = commands.add_parser("train", help="train or resume the midpoint fusion scorer")
    fit.add_argument("directory", type=Path)
    fit.add_argument("--out", type=Path, required=True)
    fit.add_argument("--epochs", type=positive, default=12)
    fit.add_argument("--seed", type=int, default=42)
    fit.add_argument("--resume", action="store_true")
    fit.add_argument("--squared-weight", type=float,
                     help="add this multiple of RGB MSE to Charbonnier loss (default 0, inherited on resume)")
    fit.add_argument("--flow-weight", type=float,
                     help="penalize excess per-pixel MSE over the average of both warps (default 0, inherited on resume)")
    fit.add_argument("--pair-weight", type=float,
                     help="train relative warp scores against RGB projections (default 0, inherited on resume)")
    fit.add_argument("--spatial-weight", type=float,
                     help="match horizontal and vertical RGB differences (default 0, inherited on resume)")
    fit.add_argument("--temporal-dir", type=Path,
                     help="training shots with consecutive numbered midpoints for temporal loss")
    fit.add_argument("--init-model", type=Path, help="start a new run from model JSON with fresh Adam state")
    fit.add_argument("--learning-rate", type=float, help="Adam step size (default 0.005, inherited on resume)")
    fit.add_argument("--temporal-weight", type=float,
                     help="weight of adjacent residual changes (default 0, inherited on resume)")
    infer = commands.add_parser("interpolate", help="generate one midpoint PNG")
    infer.add_argument("a", type=Path)
    infer.add_argument("b", type=Path)
    infer.add_argument("output", type=Path)
    mode = infer.add_mutually_exclusive_group()
    mode.add_argument("--model", type=Path)
    mode.add_argument("--flow-only", action="store_true")
    score = commands.add_parser("evaluate", help="compare blend, optical flow and learned fusion")
    score.add_argument("directory", type=Path)
    score.add_argument("--model", type=Path)
    score.add_argument("--csv", type=Path)
    score.add_argument("--maps", type=Path, help="new directory for fusion vs flow RGB error maps")
    for command in (infer, score):
        command.add_argument("--performance", action="store_true", help="D3D11 four-trial fine search")
        precision = command.add_mutually_exclusive_group()
        precision.add_argument("--luma8", action="store_true", help="D3D11 8-bit luminance pyramid")
        precision.add_argument("--luma-mixed", action="store_true", help="D3D11 8-bit luminance on the finest four levels")
    for command in (fit, infer, score):
        command.add_argument("--backend", choices=("cpu", "d3d11"), default="cpu")
        command.add_argument("--adapter", type=int, help="DXGI adapter index for D3D11")
    args = parser.parse_args()
    try:
        if args.command == "scale-model":
            export_scaled(args.source, args.output, args.scale,
                          motion_scale=args.motion_scale, score_bias=args.score_bias)
            return
        if args.command == "demo":
            if args.count < 2:
                parser.error("demo needs at least two samples for train and val")
            make_dataset(args.directory, args.count, args.seed)
            return
        if args.adapter is not None and (args.backend != "d3d11" or args.adapter < 0):
            parser.error("--adapter requires --backend d3d11 and a nonnegative index")
        if args.command in ("interpolate", "evaluate") and args.model is None:
            args.model = GPU_MODEL if args.backend == "d3d11" else DEFAULT_MODEL
        context = nullcontext()
        performance = getattr(args, "performance", False)
        luma8 = getattr(args, "luma8", False)
        luma_mixed = getattr(args, "luma_mixed", False)
        if (luma8 or luma_mixed) and args.backend != "d3d11":
            parser.error("--luma8 and --luma-mixed require --backend d3d11")
        if performance and args.backend != "d3d11":
            parser.error("--performance requires --backend d3d11")
        if args.backend == "d3d11":
            from .gpu import D3D11
            context = D3D11(args.adapter if args.adapter is not None else -1, performance=performance,
                            luma8=luma8, luma_mixed=luma_mixed)
        with context as gpu:
            if gpu:
                print(f"D3D11: {gpu.adapter}")
            if args.command == "train":
                train(args.directory, args.out, args.epochs, args.seed, args.resume, gpu,
                      args.squared_weight, args.flow_weight, args.temporal_dir, args.temporal_weight,
                      init_model=args.init_model, learning_rate=args.learning_rate,
                      pair_weight=args.pair_weight, spatial_weight=args.spatial_weight)
            elif args.command == "interpolate":
                if args.output.resolve() in (args.a.resolve(), args.b.resolve()):
                    parser.error("Output must differ from both inputs")
                model = None if args.flow_only else load_model(args.model)
                generate = gpu.interpolate if gpu else interpolate
                result = generate(read_rgb(args.a), read_rgb(args.b), model, flow_only=args.flow_only)
                write_rgb(args.output, result)
            else:
                if args.csv and args.csv.suffix.lower() != ".csv":
                    parser.error("Use a .csv output path")
                if args.maps is not None and args.maps.exists():
                    parser.error("Choose a new directory for --maps")
                evaluate(args.directory, load_model(args.model), args.csv, gpu, args.maps)
    except (ValueError, OSError, KeyError, RuntimeError, FloatingPointError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
