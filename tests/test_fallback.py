import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.data import synthetic
from frayxel.fallback import block_indices, export_shader, fit, gradients, inputs, predict
from frayxel.gpu import D3D11
from frayxel.model import GPU_MODEL

DLL = Path(os.environ.get("FRAYXEL_DLL", "build/Release/frayxel_gpu.dll"))


class FallbackTests(unittest.TestCase):
    def test_whole_blocks_on_odd_image(self):
        ids = block_indices(9, 13, np.random.default_rng(2)).reshape(-1, 4, 4)
        self.assertEqual(ids.shape, (6, 4, 4))
        self.assertEqual(len(np.unique(ids)), 96)
        self.assertTrue((ids // 13 < 8).all() and (ids % 13 < 12).all())
        np.testing.assert_equal(np.diff(ids, axis=2), 1)
        np.testing.assert_equal(np.diff(ids, axis=1), 13)
        with self.assertRaises(ValueError):
            block_indices(64, 64, np.random.default_rng(2), 4097)

    def test_exchange_symmetry_and_independent_tiles(self):
        rng = np.random.default_rng(72)
        features = rng.random((32, 2, 8))
        colors = rng.random((32, 3, 3))
        left, right = rng.random((2, 32, 3))
        x, flow, warps = inputs(features, colors, left, right)
        swapped = features[:, ::-1].copy()
        swapped[:, 0, 4:6] = features[:, 0, [5, 4]]
        reverse = inputs(swapped, colors[:, [1, 0, 2]], right, left)
        for a, b in zip((x, flow, warps), reverse):
            np.testing.assert_allclose(a, b)
        for tile in (x[:16], x[16:]):
            expected = tile[:, [0, 2, 3, 4]].mean(0)
            np.testing.assert_allclose(tile[:, 8:], np.tile(expected, (16, 1)))

    def test_gradient_and_bounded_mix(self):
        rng = np.random.default_rng(4)
        x = rng.random((32, 12))
        labels = rng.random((32, 3))
        model = dict(w=rng.normal(size=(12, 4)), b=rng.normal(size=4),
                     v=rng.normal(size=4), a=np.array([-.4]))

        def loss():
            alpha, _, _ = predict(x, model)
            u, v, edge = labels.T
            return 100 * np.mean((1 + edge) * (.5 * u * alpha**2 - v * alpha))

        alpha, _, _ = predict(x, model)
        self.assertTrue(np.all((alpha >= .1 * x[:, 5]) & (alpha <= .5 + .1 * x[:, 5])))
        for name, grad in gradients(x, labels, model).items():
            direction = rng.normal(size=grad.shape)
            model[name] += direction * 1e-6
            upper = loss()
            model[name] -= direction * 2e-6
            lower = loss()
            model[name] += direction * 1e-6
            self.assertAlmostEqual(np.sum(grad * direction), (upper - lower) / 2e-6, places=6)

    def test_seeded_fit_and_shader_export(self):
        rng = np.random.default_rng(44)
        groups = [(rng.random((64, 12), dtype="f"), rng.random((64, 3), dtype="f")) for _ in range(4)]
        model = fit(groups, steps=4)
        repeated = fit(groups, steps=4)
        for name in model:
            np.testing.assert_array_equal(model[name], repeated[name])
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        shader = export_shader(source, model)
        self.assertIn("GroupMemoryBarrierWithGroupSync()", shader)
        self.assertIn("if (all(outID < size))", shader)
        with self.assertRaises(ValueError):
            export_shader(shader, model)

    @unittest.skipUnless(os.name == "nt" and DLL.is_file(), "D3D11 build required")
    def test_export_on_partial_gpu_tiles(self):
        rng = np.random.default_rng(44)
        model = dict(w=rng.normal(size=(12, 4)), b=rng.normal(size=4),
                     v=rng.normal(size=4), a=np.array([-.5]))
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        left, _, right = synthetic(44)
        left, right = left[:-3, :-1], right[:-3, :-1]
        h, w = left.shape[:2]
        # Include every lane of the last group, even where input coordinates clamp.
        y, x = np.mgrid[:h + 3, :w + 1]
        ids = (np.minimum(y, h - 1) * w + np.minimum(x, w - 1))
        ids = ids.reshape((h + 3) // 4, 4, (w + 1) // 4, 4).transpose(0, 2, 1, 3).ravel()
        with tempfile.TemporaryDirectory() as tmp:
            shader = Path(tmp) / "fallback.hlsl"
            shader.write_text("#define FX_PROBE_BLEND 1\n" + export_shader(source, model), encoding="utf8")
            with D3D11(shader=shader, luma8=True) as gpu:
                features, colors = gpu.samples(left, right, ids)
                result = gpu.interpolate(left, right, flow_only=True)
        a, b = (im.reshape(-1, 3)[ids].astype(np.float32) / 255 for im in (left, right))
        values, _, warped = inputs(features, colors, a, b)
        alpha = predict(values, model)[0][:, None]
        expected = warped + alpha * (colors[:, 2] - warped)
        np.testing.assert_allclose(result.reshape(-1, 3)[ids], expected * 255, atol=1, rtol=0)
