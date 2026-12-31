"""Frayxel SDR color restoration. Only NumPy and the local HLSL template are needed."""
import argparse
import json
from pathlib import Path

import numpy as np


# Deployed mode -> (archived score function id, inputs, Adam steps).
# 520 is the teacher. 30002 and 30006 share an 8-input layout but not the features.
HEADS = {520: (520, 16, 3600), 30002: (518, 8, 3600), 30006: (518, 8, 3600),
         31012: (519, 12, 3600), 32013: (509, 12, 6400)}


def validate(mode, params):
    dim = HEADS[mode][1]
    shapes = {"bias": (1,), "out": (dim, 1)}
    if mode == 32013:
        shapes.update(hidden=(dim, 4), offset=(4,), out=(4, 1))
    if set(params) != set(shapes) or any(
        params[k].shape != shape or not np.isfinite(params[k]).all() for k, shape in shapes.items()
    ):
        raise ValueError(f"Invalid parameters for mode {mode}")


def load(mode, path):
    params = {k: np.asarray(v, np.float32) for k, v in json.loads(Path(path).read_bytes()).items()}
    validate(mode, params)
    return params


def encode(params):
    return json.dumps({k: v.tolist() for k, v in params.items()}, allow_nan=False).encode()


def forward(params, x):
    z = x
    if "hidden" in params:
        z = np.maximum(0, x @ params["hidden"] + params["offset"])
    return (z @ params["out"] + params["bias"])[:, 0], z


def predict(params, x):
    return np.clip(forward(params, x)[0], 0, 1)


def dataset(mode, rows, teachers=None):
    """Accept the 28/32-float candidate records from glyph or signals, never whole frames."""
    rows = np.asarray(rows, dtype=np.float32)
    width = 32 if mode in (31012, 32013) else 28
    if rows.ndim != 2 or rows.shape[1] != width or not np.isfinite(rows).all():
        raise ValueError(f"Expected finite N x {width} candidate records")
    if mode in (30006, 31012, 32013):
        rows = rows[(rows[:, 3] < .10) & (rows[:, 0] > .135 + 2 * rows[:, 3])]
    if not len(rows):
        raise ValueError("No eligible samples")
    rgb, raw = rows[:, 16:19], rows[:, 20:23]
    x = rows[:, :8].copy()
    if mode == 520:
        x = rows[:, :16].copy()
    elif mode != 30002:
        x[:, 1] = np.abs((raw - rgb) @ np.array([.25, .5, .25], np.float32))
        x[:, 2] = np.abs(raw.max(1) - rgb.max(1))
        if width == 32:
            x = np.column_stack((x, rows[:, 28:32]))

    step = (raw - rgb) * rows[:, 7:8]
    err = rgb - rows[:, 24:27]
    # Freeze risk weights against ground truth before blending the teacher targets.
    labels = rows[:, 27]
    weight = np.ones(len(rows), np.float32)
    weight[(labels == 1) | (labels == 2)] = .20
    weight[labels >= 3] = 2
    gain = np.square(err).sum(1) - np.square(err + step).sum(1)
    scale = weight * (1 + 3 * (gain < 0))
    if teachers is not None:
        if mode == 520 or len(teachers) != 2:
            raise ValueError("Distillation requires a student and two 520 teachers")
        for teacher in teachers:
            validate(520, teacher)
        a, b = (predict(p, rows[:, :16]) for p in teachers)
        err = .25 * err - .75 * (.5 * (a + b))[:, None] * step
    return x, step, err, scale


def fit(mode, rows, teachers=None, *, steps=None, seed=7321):
    """Single color-correction candidate per pixel. Fold normalization into the first layer."""
    _, dim, default_steps = HEADS[mode]
    steps = default_steps if steps is None else steps
    if steps <= 0:
        raise ValueError("Steps must be positive")
    x, step, err, scale = dataset(mode, rows, teachers)
    mean = x.mean(0, dtype=np.float64).astype(np.float32)
    sd = np.maximum(.10, x.std(0, dtype=np.float64).astype(np.float32))
    rng = np.random.default_rng(seed)
    p = {"bias": np.array([.12], np.float32)}
    if mode == 32013:
        p["hidden"] = rng.normal(0, .22, (dim, 4)).astype(np.float32)
        p["offset"] = np.full(4, .20, np.float32)
    p["out"] = rng.normal(0, .035, (4 if mode == 32013 else dim, 1)).astype(np.float32)
    avg = {k: np.zeros_like(v) for k, v in p.items()}
    var = {k: np.zeros_like(v) for k, v in p.items()}
    for it in range(1, steps + 1):
        idx = rng.integers(len(x), size=1024)
        batch = (x[idx] - mean) / sd
        u, z = forward(p, batch)
        b = np.clip(u, 0, 1)
        v = step[idx]
        grad = ((err[idx] + b[:, None] * v) * v).sum(1) * scale[idx]
        # Outside the clamp only pass the gradient pointing back into the valid interval.
        inside = ((b <= 0) & (grad < 0)) | ((b >= 1) & (grad > 0))
        g = np.where((b > 0) & (b < 1), grad, .01 * inside * grad + .0005 * (u - b))
        g = (g.astype(np.float32) / len(idx))[:, None]
        dp = {"bias": g.sum(0), "out": z.T @ g}
        if "hidden" in p:
            dz = (g @ p["out"].T) * (z > 0)
            dp.update(hidden=batch.T @ dz, offset=dz.sum(0))
        rate = .00025 + .005 * (.5 + .5 * np.cos(np.pi * it / steps))
        rate = np.float32(rate * np.sqrt(1 - .999**it) / (1 - .9**it))
        for k in p:
            avg[k] = .9 * avg[k] + .1 * dp[k]
            var[k] = .999 * var[k] + .001 * dp[k]**2
            p[k] -= rate * avg[k] / (np.sqrt(var[k]) + 1e-8)
    w, bias = ("hidden", "offset") if "hidden" in p else ("out", "bias")
    p[w] /= sd[:, None]
    p[bias] -= mean @ p[w]
    validate(mode, p)
    return p


def score_hlsl(mode, p):
    """Keep the archived formatting so a function can be verified by its digest."""
    validate(mode, p)
    name, dim, _ = HEADS[mode]

    def number(value):
        s = format(float(value), ".9g")
        return s if "." in s or "e" in s else s + ".0"

    def vec(values):
        return "float4(" + ",".join(map(number, values)) + ")"

    lines = [f"float score{name}(float4 a,float4 b,float4 c,float4 d) {{"]
    terms = [number(p["bias"][0])]
    if "hidden" in p:
        lines.append("    float4 u0=" + vec(p["offset"]) + ";")
        for i, row in enumerate(p["hidden"]):
            lines.append(f"    u0+={'abc'[i // 4]}[ {i % 4} ]*{vec(row)};")
        terms.append("dot(max(u0,0)," + vec(p["out"][:, 0]) + ")")
    else:
        for j, arg in enumerate("abcd"[:dim // 4]):
            terms.append(f"dot({arg},{vec(p['out'][4*j:4*j+4, 0])})")
    lines.append("    return saturate(" + "+".join(terms) + ");")
    return "\n".join(lines + ["}\n"])


def export(mode, params):
    source = score_hlsl(mode, params)
    if mode in (31012, 32013):
        template = Path(__file__).with_name("restore.hlsli").read_text(encoding="utf8")
        source += template.replace("FRAYXEL_SCORE", f"score{HEADS[mode][0]}")
    return source.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", type=int, choices=HEADS)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--samples", type=Path, help="Captured candidate rows (.npy)")
    source.add_argument("--weights", type=Path, help="Re-export a fitted JSON model")
    parser.add_argument("--teachers", type=Path, nargs=2, metavar=("SYNTHETIC", "REAL"))
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    if args.weights:
        if args.teachers:
            parser.error("--teachers is only used for training")
        params = load(args.mode, args.weights)
    else:
        teachers = [load(520, f) for f in args.teachers] if args.teachers else None
        params = fit(args.mode, np.load(args.samples, allow_pickle=False), teachers)
    shader = export(args.mode, params)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "weights.json").write_bytes(encode(params))
    (args.out / "score.hlsli").write_bytes(shader)
    print(args.out, sum(v.size for v in params.values()), "parameters")


if __name__ == "__main__":
    main()
