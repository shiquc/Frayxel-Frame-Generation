"""Offline 4x4 context model for the luma8 optical-flow fallback experiment."""

import argparse
import io
import tempfile
from pathlib import Path

import numpy as np

from .candidates import dot
from .data import triplets
from .flow_oracle import flow_blend
from .gpu import D3D11
from .model import GPU_MODEL, atomic_write
from .sequences import contours
from .train import adam


SCALE = np.array([5, 4, 4, 4, 4, 5, .8, .7], dtype=np.float32)
CONTEXT = [0, 2, 3, 4]


def block_indices(height, width, rng, count=1024):
    """Sample full 4x4 blocks without replacement, in raster order within a block."""
    cols = width // 4
    total = (height // 4) * cols
    if not total or not 1 <= count <= 4096:
        raise ValueError("Need a full block and 1 to 4096 requested blocks")
    blocks = rng.choice(total, size=min(count, total), replace=False)
    origin = (blocks // cols * width + blocks % cols) * 4
    offsets = np.arange(4)[:, None] * width + np.arange(4)
    return (origin[:, None, None] + offsets).ravel()


def inputs(features, colors, left, right):
    """All arguments are aligned rows of 16 samples. No reference image is used."""
    flow, warped, fallback = flow_blend(features, colors)
    a, b, raw = colors.transpose(1, 0, 2)
    ea, eb = features[:, 0, 4:6].T
    distance = np.linalg.norm(features[:, :, 6:8].sum(1), axis=1)
    values = np.stack([np.minimum(ea, eb), np.maximum(ea, eb),
                       np.abs(left - right).max(1), np.abs(a - b).max(1),
                       np.abs(warped - raw).max(1), fallback[:, 0],
                       np.minimum(features[:, :, 2].max(1), 2),
                       np.minimum(.25 * distance, 2)], axis=1) * SCALE
    pooled = values.reshape(-1, 16, 8).mean(1)[:, CONTEXT]
    return np.column_stack((values, np.repeat(pooled, 16, axis=0))), flow, warped


def examples(gpu, root):
    rng = np.random.default_rng(4400)
    rows = []
    for name, a, target, b in triplets(root):
        ids = block_indices(*a.shape[:2], rng)
        f, c = gpu.samples(a, b, ids)
        left, y, right = (im.reshape(-1, 3)[ids].astype(np.float32) / 255 for im in (a, target, b))
        x, flow, warped = inputs(f, c, left, right)
        if len(rows) % 12 == 0:
            actual = gpu.interpolate(a, b, flow_only=True).reshape(-1, 3)[ids]
            if not np.allclose(actual, flow * 255, atol=1, rtol=0):
                raise RuntimeError(f"Probe mismatch in {name}")
        u, v = c[:, 2] - warped, y - warped
        moving = np.abs(left - right).max(1) > 12 / 255
        edge = moving & (contours(target)[1].ravel()[ids] > 0)
        rows.append((x, np.column_stack((dot(u, u), dot(u, v), edge))))
    return tuple(np.concatenate(parts) for parts in zip(*rows))


def predict(x, model):
    hidden = np.maximum(0, x @ model["w"] + model["b"])
    logit = hidden @ model["v"] + model["a"]
    gate = 1 / (1 + np.exp(-np.clip(logit, -20, 20)))
    return .5 * (gate + x[:, 5] / SCALE[5]), gate, hidden


def gradients(x, labels, model):
    alpha, gate, hidden = predict(x, model)
    # For output W + alpha*(raw-W), d(half SSE)/d(alpha) = alpha*u - v.
    u, v, edge = labels.T
    grad = (alpha * u - v) * (.5 * gate * (1 - gate)) * (1 + edge) * 100 / len(x)
    dh = grad[:, None] * model["v"] * (hidden > 0)
    return dict(w=x.T @ dh, b=dh.sum(0), v=hidden.T @ grad, a=np.array([grad.sum()]))


def fit(groups, steps=2400, seed=444):
    if len(groups) != 4 or steps <= 0:
        raise ValueError("Expected four training partitions and positive step count")
    rng = np.random.default_rng(seed)
    model = dict(w=rng.normal(0, .22, (12, 4)).astype("f"), b=rng.uniform(-.05, .2, 4).astype("f"),
                 v=rng.normal(0, .18, 4).astype("f"), a=np.array([-2.5], dtype="f"))
    first, second = [{k: np.zeros_like(v) for k, v in model.items()} for _ in range(2)]
    for step in range(1, steps + 1):
        x, y = groups[rng.choice(4, p=[.16, .23, .23, .38])]
        index = rng.integers(0, len(x), size=1024)
        grads = gradients(x[index], y[index], model)
        adam(model, first, second, grads, step, .008 if step <= .75 * steps else .002)
    return model


def export_shader(source, model):
    """Bake the experimental gate into a separate shader for the existing flow-only entry."""
    def vector(values):
        return "float4(" + ", ".join(f"{x:.9e}" for x in values) + ")"

    weights = model["w"] * np.concatenate((SCALE, SCALE[CONTEXT]))[:, None]
    code = """
    // Match inputs() after HUD protection has replaced the warped colors.
    float4 local0 = float4(error, max(residual.x, residual.y), a.f1.z, difference(a.rgb, b.rgb));
    float4 local1 = float4(difference(rgb, raw), fallback, min(2, max(a.f0.z, b.f0.z)),
                           min(2, .25 * length(separation)));
    uint cell = (tid.x >> 2) + 2 * (tid.y >> 2);
    uint lane = (tid.x & 3) + 4 * (tid.y & 3);
    pooled[cell * 16 + lane] = float4(local0.xzw, local1.x);
    GroupMemoryBarrierWithGroupSync();
    float4 context = 0;
    [unroll] for (uint i = 0; i < 16; ++i) context += pooled[cell * 16 + i];
    context *= .0625;
"""
    code += f"    float4 hidden = {vector(model['b'])};\n"
    for i, row in enumerate(weights):
        value = ("local0", "local1", "context")[i // 4]
        code += f"    hidden += {value}.{'xyzw'[i % 4]} * {vector(row)};\n"
    code += f"    float score = dot(max(0, hidden), {vector(model['v'])}) + ({model['a'][0]:.9e});\n"
    code += "    fallback = .5 * (fallback + 1 / (1 + exp(-clamp(score, -20, 20))));\n"
    # All lanes must reach the barrier, including those outside a partial tile.
    start = "[numthreads(8,8,1)]\nvoid compose(uint2 id : SV_DispatchThreadID) {\n    if (any(id >= size)) return;"
    head = """#define FX_GROUP_FALLBACK 1
#ifdef FX_FLOW_ONLY
groupshared float4 pooled[64];
#endif
[numthreads(8,8,1)]
void compose(uint2 outID : SV_DispatchThreadID, uint2 tid : SV_GroupThreadID) {
    uint2 id = min(outID, size - 1);"""
    blend = "    rgb = lerp(rgb, raw, fallback);"
    store = "    outputImage[id] = float4(rgb, 1);"
    if any(source.count(token) != 1 for token in (start, blend, store)):
        raise ValueError("Expected the matching midpoint shader")
    return source.replace(start, head).replace(blend, code + blend).replace(
        store, "    if (all(outID < size)) outputImage[id] = float4(rgb, 1);")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("train", type=Path, help="Root with games, maze, maze120 and synthetic partitions")
    parser.add_argument("out", type=Path, help="New experiment directory")
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new experiment directory")
    source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "probe.hlsl"
        probe.write_text("#define FX_PROBE_BLEND 1\n" + source, encoding="utf8")
        with D3D11(args.adapter, shader=probe, luma8=True) as gpu:
            print(gpu.adapter, flush=True)
            groups = [examples(gpu, args.train / name) for name in ("games", "maze", "maze120", "synthetic")]
    model = fit(groups)
    shader = export_shader(source, model)
    buffer = io.BytesIO()
    np.savez(buffer, **model)
    args.out.mkdir(parents=True)
    atomic_write(args.out / "fallback.npz", buffer.getvalue())
    atomic_write(args.out / "fallback.hlsl", shader.encode())


if __name__ == "__main__":
    main()
