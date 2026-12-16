import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel import interpolate, load_model
from frayxel.__main__ import edge_error, excess_error, fusion_gain, fusion_map
from frayxel.data import make_dataset, synthetic
from frayxel.model import GPU_MODEL, export_scaled, gradients, initialize, predict
from frayxel.train import train


class ReferenceTests(unittest.TestCase):
    def test_fusion_map(self):
        target = np.full((2, 3, 3), 100, np.uint8)
        flow, result = target.copy(), target.copy()
        flow[:, 0] = 220
        result[:, 1] = 0
        heat = fusion_map(target, flow, result)
        self.assertEqual(heat.dtype, np.uint8)
        np.testing.assert_array_equal(heat[0], [[38, 226, 185], [255, 121, 63], [28, 28, 28]])

    def test_excess_error_pools_channels_before_clamping(self):
        flow = np.array([[[4, 0, 0], [0, 9, 0]]], np.float32)
        fused = np.array([[[0, 1, 9], [0, 0, 0]]], np.float32)
        self.assertEqual(excess_error(flow, fused), 6)
        self.assertEqual(excess_error(fused, flow), 9)
        self.assertEqual(excess_error(flow, flow), 0)

    def test_fusion_gain(self):
        self.assertAlmostEqual(fusion_gain(10, 1), 10)
        self.assertAlmostEqual(fusion_gain(1, 10), -10)
        self.assertEqual(fusion_gain(0, 0), 0)
        self.assertEqual(fusion_gain(1, 0), np.inf)
        self.assertEqual(fusion_gain(0, 1), -np.inf)

    def test_score_scaling_preserves_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scaled.json"
            original = load_model(GPU_MODEL)
            for invalid in (-1, 0, np.inf, np.nan, 1e-60):
                with self.assertRaises(ValueError):
                    export_scaled(GPU_MODEL, path, invalid)
            export_scaled(GPU_MODEL, path, .5)
            with self.assertRaises(ValueError):
                export_scaled(GPU_MODEL, path, 1)
            scaled = load_model(path)
            for key in ("w", "b"):
                np.testing.assert_array_equal(original[key], scaled[key])
            features = np.random.default_rng(42).random((3, 2, 8), dtype=np.float32)
            features[..., 7] = [[0, 0], [1, 0], [1, 1]]
            colors = np.ones((3, 3, 3), np.float32)
            expected = np.sqrt(predict(features, colors, original)[1])
            expected /= expected.sum(axis=1, keepdims=True)
            weights = predict(features, colors, scaled)[1]
            np.testing.assert_allclose(weights, expected, atol=1e-6)
            np.testing.assert_array_equal(weights[-1], [0, 0, 1])

    def test_calibration_matches_explicit_feature_and_score_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calibrated.json"
            for options in ({"motion_scale": 0}, {"motion_scale": np.nan}, {"score_bias": np.inf}):
                with self.assertRaises(ValueError):
                    export_scaled(GPU_MODEL, path, 1, **options)
            export_scaled(GPU_MODEL, path, .8, motion_scale=1.3, score_bias=-.25)
            f = np.random.default_rng(42).random((3, 2, 8), dtype=np.float32)
            f[..., 7] = [[0, 0], [0, 1], [1, 1]]
            colors = np.zeros((3, 3, 3), np.float32)
            actual = predict(f, colors, load_model(path))[1]
            f[..., 3] *= 1.3
            expected = predict(f, colors, load_model(GPU_MODEL))[1] ** .8
            expected[:, :2] *= np.exp(-.25)
            expected /= expected.sum(axis=1, keepdims=True)
            np.testing.assert_allclose(actual, expected, atol=1e-6)

    def test_edge_error_uses_only_reference_edges(self):
        target = np.zeros((32, 32, 3), np.uint8)
        result = target.copy()
        result[:, :4] = 255
        self.assertEqual(edge_error(target, result), (0, 0))
        target[:, 16:] = 255
        result[:, 16:] = 255
        result[:, 16, 0] = 0
        # Only one channel at the actual edge differs inside the 5-pixel band.
        self.assertEqual(edge_error(target, result), (32 * 255, 32 * 5 * 3))

    def test_rgb_and_symmetry(self):
        a, _, b = synthetic(12)
        static = interpolate(a, a)
        np.testing.assert_array_equal(static, a)
        self.assertFalse(np.shares_memory(static, a))
        forward = interpolate(a, b)
        reverse = interpolate(b, a)
        np.testing.assert_allclose(forward, reverse, atol=1)
        self.assertEqual(forward.dtype, np.uint8)
        self.assertFalse(np.array_equal(forward, a))
        self.assertFalse(np.array_equal(forward, b))
        with self.assertRaises(ValueError):
            interpolate(a, b[1:])

    def test_visibility_gradient(self):
        rng = np.random.default_rng(2)
        features = rng.random((40, 2, 8), dtype=np.float32)
        features[..., 7] = 0
        colors = rng.random((40, 3, 3), dtype=np.float32)
        target = rng.random((40, 3), dtype=np.float32)
        params = initialize(3)
        _, grads = gradients(features, colors, target, params)
        for key, param in params.items():
            index = np.unravel_index(np.abs(grads[key]).argmax(), param.shape)
            old = param[index]
            param[index] = old + 0.001
            high, _ = gradients(features, colors, target, params)
            param[index] = old - 0.001
            low, _ = gradients(features, colors, target, params)
            param[index] = old
            self.assertAlmostEqual(float(grads[key][index]), (high - low) / .002, delta=1e-4)

    def test_pair_projection_gradient_and_symmetry(self):
        rng = np.random.default_rng(18)
        f = rng.random((16, 2, 8))
        f[:, :, 7] = 0
        c = rng.random((16, 3, 3))
        y = rng.random((16, 3))
        p = {k: v.astype(np.float64) for k, v in initialize(24).items()}
        loss, g = gradients(f, c, y, p, pair_weight=8)
        rev, flipped = gradients(f[:, ::-1], c[:, [1, 0, 2]], y, p, pair_weight=8)
        self.assertAlmostEqual(loss, rev)
        self.assertGreater(loss, gradients(f, c, y, p)[0])
        for key, tensor in p.items():
            np.testing.assert_allclose(g[key], flipped[key], atol=1e-9)
            for i in np.ndindex(tensor.shape):
                original = tensor[i]
                tensor[i] = original + 1e-5
                high = gradients(f, c, y, p, pair_weight=8)[0]
                tensor[i] = original - 1e-5
                low = gradients(f, c, y, p, pair_weight=8)[0]
                tensor[i] = original
                self.assertAlmostEqual(g[key][i], (high - low) / 2e-5, delta=1e-7)

    def test_pair_ignores_missing_and_identical_warps(self):
        rng = np.random.default_rng(18)
        f = rng.random((4, 2, 8), dtype=np.float32)
        f[..., 7] = [[1, 0], [0, 1], [1, 1], [0, 0]]
        c = rng.random((4, 3, 3), dtype=np.float32)
        c[3, 0] = c[3, 1]
        y = rng.random((4, 3), dtype=np.float32)
        p = initialize(2)
        base, g = gradients(f, c, y, p)
        loss, actual = gradients(f, c, y, p, pair_weight=1)
        self.assertEqual(base, loss)
        for key in p:
            np.testing.assert_array_equal(g[key], actual[key])

    def test_pair_training_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 4, 42)
            data = root / "data/train"
            out = root / "split"
            for invalid in (-1, np.inf, np.nan):
                with self.assertRaisesRegex(ValueError, "Pair weight"):
                    train(data, out, 1, 1, False, pair_weight=invalid)
            train(data, out, 1, 1, False, pair_weight=0.25)
            with self.assertRaisesRegex(ValueError, "pair weight"):
                train(data, out, 2, 1, True, pair_weight=0)
            train(data, out, 2, 99, True)
            train(data, root / "full", 2, 1, False, pair_weight=0.25)
            model = json.loads((out / "model.json").read_bytes())
            self.assertEqual(model["metadata"]["pair_weight"], 0.25)
            self.assertEqual(model, json.loads((root / "full/model.json").read_bytes()))

    def test_fine_tuning_starts_fresh_and_resumes_without_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 4, 42)
            data = root / "data/train"
            source = root / "source.json"
            source.write_bytes(GPU_MODEL.read_bytes())
            original = load_model(source)
            run = root / "split"
            for invalid in (0, -1, np.nan, np.inf, 1e-60):
                with self.assertRaisesRegex(ValueError, "Learning rate"):
                    train(data, run, 1, 5, False, learning_rate=invalid)
            for out, epochs in ((run, 1), (root / "full", 2)):
                train(data, out, epochs, 5, False, init_model=source, learning_rate=.0001)
            first = load_model(run / "model.json")
            for key in first:
                np.testing.assert_allclose(first[key], original[key], atol=.002)
            self.assertTrue(any(np.any(first[k] != original[k]) for k in first))
            with self.assertRaisesRegex(ValueError, "init-model"):
                train(data, run, 2, 5, True, init_model=source)
            with self.assertRaisesRegex(ValueError, "learning rate"):
                train(data, run, 2, 5, True, learning_rate=.005)
            source.unlink()
            train(data, run, 2, 5, True)
            model = json.loads((run / "model.json").read_bytes())
            self.assertEqual(model["metadata"]["learning_rate"], .0001)
            self.assertEqual(model["metadata"]["init_sha256"], hashlib.sha256(GPU_MODEL.read_bytes()).hexdigest())
            self.assertEqual(model, json.loads((root / "full/model.json").read_bytes()))

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 4, 42)
            data = root / "data/train"
            train(data, root / "continuous", 2, 5, False)
            train(data, root / "split", 1, 5, False)
            # Checkpoints before configurable learning rates used Adam at 0.005.
            checkpoint = root / "split/checkpoint.npz"
            with np.load(checkpoint, allow_pickle=False) as saved:
                arrays = dict(saved)
            metadata = json.loads(arrays["metadata"].item())
            self.assertEqual(metadata.pop("learning_rate"), .005)
            arrays["metadata"] = json.dumps(metadata)
            np.savez(checkpoint, **arrays)
            train(data, root / "split", 2, 5, True)
            full = load_model(root / "continuous/model.json")
            split = load_model(root / "split/model.json")
            for key in full:
                np.testing.assert_allclose(split[key], full[key], atol=1e-6)
            with self.assertRaisesRegex(ValueError, "data changed"):
                train(root / "data/val", root / "split", 3, 5, True)


if __name__ == "__main__":
    unittest.main()
