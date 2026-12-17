"""Prepare native frame sequences split by game, and evaluate consecutive midpoints."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from .core import validate
from .data import read_rgb, triplets, write_rgb
from .model import GPU_MODEL, atomic_write, load_model


def _valid_range(item):
    first, last = item.get("first"), item.get("last")
    return type(first) is int and type(last) is int and 0 <= first <= last - 2 <= 99997


def _reference_shots(paths):
    """Carry previous split assignments forward without copying any images."""
    records = {}
    for path in paths:
        lock = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if (not isinstance(lock, dict) or lock.get("format") != "frayxel-sequences-v1"
                or not isinstance(lock.get("shots"), list) or not lock["shots"]
                or not isinstance(lock.get("reference_shots", []), list)):
            raise ValueError(f"Invalid sequence lock: {path}")
        for item in lock.get("reference_shots", []) + lock["shots"]:
            if not isinstance(item, dict):
                raise ValueError(f"Invalid reference shot: {path}")
            game, shot, split = (item.get(k) for k in ("game", "shot", "split"))
            hashes = item.get("rgb_sha256")
            if (split not in ("train", "val", "test")
                    or not all(isinstance(k, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", k)
                               for k in (game, shot))
                    or not isinstance(hashes, list) or len(hashes) < 3
                    or not all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)
                    or not _valid_range(item)
                    or len(hashes) != item["last"] - item["first"] + 1
                    or any(a == b for a, b in zip(hashes, hashes[1:]))):
                raise ValueError(f"Invalid reference shot or frame hashes: {path}")
            # Some historical batches reuse a shot number with different frames.
            key = (game.lower(), shot.lower(), split, tuple(hashes))
            records[key] = {k: item[k] for k in ("game", "shot", "split", "first", "last", "rgb_sha256")}
    return list(records.values())


def _publish_staging(staging, output):
    # A Windows reader can briefly hold the newly written tree open. Keep
    # publication atomic and propagate persistent errors without copying data.
    delays = (0.025, 0.05, 0.1, 0.2, 0.4)
    for attempt in range(len(delays) + 1):
        if output.exists():
            raise FileExistsError(f"Output directory already exists: {output}")
        try:
            staging.rename(output)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == len(delays):
                raise
            time.sleep(delays[attempt])


def prepare(manifest, output, *, reference_locks=()):
    """Each entry describes one continuous shot. Never split after sampling."""
    manifest, output = Path(manifest), Path(output)
    if output.exists():
        raise ValueError("Choose a new output directory")
    entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected a nonempty list of shots")
    games, frames, shots = {}, {}, set()
    references = _reference_shots(reference_locks)
    for item in references:
        game, shot, split = item["game"].lower(), item["shot"].lower(), item["split"]
        if games.setdefault(game, split) != split:
            raise ValueError(f"Game in multiple reference splits: {game}")
        shots.add((game, shot))
        for digest in item["rgb_sha256"]:
            if frames.setdefault(digest, split) != split:
                raise ValueError("Identical frame in multiple reference splits")
    for item in entries:
        split, game, shot = (item[k] for k in ("split", "game", "shot"))
        if split not in ("train", "val", "test"):
            raise ValueError("Unknown split")
        if not all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", k) for k in (game, shot)):
            raise ValueError("Use lowercase IDs without path separators")
        if games.setdefault(game, split) != split:
            raise ValueError(f"Game in multiple splits: {game}")
        if (game, shot) in shots:
            raise ValueError(f"Duplicate shot: {game}/{shot}")
        shots.add((game, shot))
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("directory", "source", "rights")):
            raise ValueError("Document the directory, source and permitted use")
        if split == "train" and item.get("training_allowed") is not True:
            raise ValueError(f"No training permission recorded for {game}")
        if item.get("native") is not True or not math.isfinite(item["fps"]) or item["fps"] < 59:
            raise ValueError("Expected native frames at 59 fps or above")
        if not _valid_range(item):
            raise ValueError("Expected at least three frames numbered 00000 to 99999")
    if set(games.values()) != {"train", "val", "test"}:
        raise ValueError("Provide separate train, val and test games")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staging = Path(tmp) / "data"
        for item in entries:
            split = item["split"]
            dest = staging / split / item["game"] / item["shot"]
            source = manifest.parent / item["directory"]
            window, digests = [], []
            for index in range(item["first"], item["last"] + 1):
                frame = read_rgb(source / f"{index:05d}.png")
                validate(window[-1] if window else frame, frame)
                digest = hashlib.sha256(frame).hexdigest()
                if digests and digest == digests[-1]:
                    raise ValueError(f"Repeated consecutive frame: {source}/{index}")
                if frames.setdefault(digest, split) != split:
                    raise ValueError(f"Identical frame in multiple splits: {source}/{index}")
                digests.append(digest)
                window.append(frame)
                if len(window) == 3:
                    for name, image in zip(("a", "mid", "b"), window):
                        write_rgb(dest / f"{index-1:05d}" / (name + ".png"), image)
                    window = window[-1:]
            item["rgb_sha256"] = digests
            item["triplets"] = (len(digests) - 1) // 2
        lock = {"format": "frayxel-sequences-v1", "shots": entries}
        if references:
            lock["reference_shots"] = references
        (staging / "frayxel-sequences.lock.json").write_text(json.dumps(lock, indent=2), encoding="utf-8")
        _publish_staging(staging, output)


def contours(image):
    edges = cv2.Canny(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY), 60, 140)
    return edges, cv2.dilate(edges, np.ones((5, 5), np.uint8))


def contour_counts(result, reference):
    """Unmatched output and reference edges outside a two-pixel square tolerance."""
    edges, band = reference
    predicted, covered = contours(result)
    return (cv2.countNonZero(cv2.subtract(predicted, band)),
            cv2.countNonZero(cv2.subtract(edges, covered)), cv2.countNonZero(edges))


def masked_l1(a, b, mask):
    """Sum RGB differences without OpenCV's masked two-input norm path."""
    # That overload can crash on 720p three-channel images on Windows.
    # Signed residuals are in [-255, 255], so their difference fits int16.
    return sum(cv2.sumElems(cv2.copyTo(cv2.absdiff(a, b), mask)))


def measure(result, target, moving, previous):
    """Return additive totals. Temporal error compares adjacent signed residuals."""
    residual = cv2.subtract(result, target, dtype=cv2.CV_16S)
    mask = moving.astype(np.uint8, copy=False)
    values = [target.size, cv2.norm(result, target, cv2.NORM_L2SQR),
              masked_l1(result, target, mask), 3 * cv2.countNonZero(mask),
              cv2.norm(residual, previous, cv2.NORM_L1) if previous is not None else 0,
              target.size if previous is not None else 0]
    return np.array(values, dtype=np.float64), residual


def compare(root, methods, output):
    """Pixel-weighted means and equally weighted temporal peaks, per shot and overall."""
    root = Path(root)
    rows = io.StringIO()
    writer = csv.writer(rows)
    writer.writerow(["shot", "mode", "pairs", "transitions", "psnr_db", "moving_mae", "temporal_mae",
                     "extra_edge_pct", "missing_edge_pct", "reference_edges",
                     "temporal_p95", "temporal_max", "worst_transition_end",
                     "moving_edge_pixels", "moving_edge_mae",
                     "moving_edge_transition_pixels", "moving_edge_temporal_mae"])
    totals = {name: np.zeros(13) for name in methods}
    transitions_by_mode = {name: [] for name in methods}
    count = transitions = 0

    def report(shot, sums, pairs, links, start):
        for mode, values in sums.items():
            channels, squared, error, moved, change, linked, extra, missed, edges, pixels, edge_error = values[:11]
            edge_links, edge_change = values[11:]
            db = 10 * math.log10(255 ** 2 * channels / squared) if squared else math.inf
            peaks = ["", "", ""]
            if links:
                # Pool individual transitions, never the percentiles of shots.
                samples = transitions_by_mode[mode][start:]
                errors = [error for error, _ in samples]
                worst = int(np.argmax(errors))
                peaks = [f"{np.percentile(errors, 95):.5f}", f"{errors[worst]:.5f}", samples[worst][1]]
            writer.writerow([shot, mode, pairs, links, f"{db:.5f}",
                             f"{error/moved:.5f}" if moved else "",
                             f"{change/linked:.5f}" if linked else "",
                             f"{100*extra/edges:.5f}" if edges else "",
                             f"{100*missed/edges:.5f}" if edges else "", int(edges), *peaks,
                             int(pixels), f"{edge_error/(3*pixels):.5f}" if pixels else "",
                             int(edge_links), f"{edge_change/(3*edge_links):.5f}" if edge_links else ""])

    for shot in sorted(p for p in root.glob("*/*") if p.is_dir()):
        shot_id = shot.relative_to(root).as_posix()
        sums = {name: np.zeros_like(total) for name, total in totals.items()}
        previous = {}
        end = last = previous_edges = None
        pairs = links = 0
        for name, a, target, b in triplets(shot):
            index = int(name)
            if last is not None:
                if index != last + 2 or not np.array_equal(end, a):
                    raise ValueError(f"Discontinuous triplets at {shot}/{name}")
                links += 1
            moving = cv2.bitwise_not(cv2.inRange(cv2.absdiff(a, b), (0, 0, 0), (12, 12, 12)))
            reference = contours(target)
            # Use the same reference band for every method, even if a prediction loses an edge.
            moving_edges = cv2.bitwise_and(moving, reference[1])
            pixels = cv2.countNonZero(moving_edges)
            if previous_edges is not None:
                # Include both newly visible and disappearing contours at fixed screen positions.
                transition = cv2.bitwise_or(previous_edges, moving_edges)
                transition_pixels = cv2.countNonZero(transition)
            for mode, (generate, model) in methods.items():
                result = generate(a, b, model, flow_only=model is None)
                values, residual = measure(result, target, moving, previous.get(mode))
                if previous_edges is not None:
                    change = masked_l1(residual, previous[mode], transition)
                    sums[mode][11:] += (transition_pixels, change)
                    transitions_by_mode[mode].append((values[4] / values[5], f"{shot_id}/{name}"))
                previous[mode] = residual
                sums[mode][:6] += values
                sums[mode][6:9] += contour_counts(result, reference)
                sums[mode][9:11] += (pixels, masked_l1(result, target, moving_edges))
            previous_edges = moving_edges
            pairs += 1
            last, end = index, b
        report(shot_id, sums, pairs, links, transitions)
        for mode in methods:
            totals[mode] += sums[mode]
        count += pairs
        transitions += links
    if not count:
        raise ValueError("No game/shot directories in split")
    report("ALL", totals, count, transitions, 0)
    atomic_write(output, rows.getvalue().encode())
    print("\n".join(rows.getvalue().splitlines()[-len(methods):]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("manifest", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--reference-lock", type=Path, action="append", default=[],
                       help="check game assignments and RGB hashes against a previous lock (repeatable)")
    score = commands.add_parser("compare")
    score.add_argument("split", type=Path)
    score.add_argument("--baseline", type=Path, default=GPU_MODEL)
    score.add_argument("--baseline-shader", type=Path, help="compatible reference HLSL for A/B testing")
    score.add_argument("--candidate-shader", type=Path, help="candidate HLSL (default: bundled midpoint.hlsl)")
    score.add_argument("--candidate", type=Path, required=True)
    score.add_argument("--csv", type=Path, required=True)
    score.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.manifest, args.output, reference_locks=args.reference_lock)
        else:
            from .gpu import D3D11
            if args.csv.suffix.lower() != ".csv":
                raise ValueError("Use a .csv output path")
            with (D3D11(args.adapter, shader=args.candidate_shader) as gpu,
                  D3D11(args.adapter, shader=args.baseline_shader) as old):
                print(gpu.adapter)
                methods = {"flow": (gpu.interpolate, None),
                           "baseline": (old.interpolate, load_model(args.baseline)),
                           "candidate": (gpu.interpolate, load_model(args.candidate))}
                if args.baseline_shader or args.candidate_shader:
                    methods["baseline_flow"] = (old.interpolate, None)
                    methods["shader_only"] = (gpu.interpolate, load_model(args.baseline))
                compare(args.split, methods, args.csv)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
