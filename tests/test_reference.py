import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel import interpolate, load_model
from frayxel.__main__ import edge_error
from frayxel.data import make_dataset, synthetic
from frayxel.model import gradients, initialize
from frayxel.train import train


class ReferenceTests(unittest.TestCase):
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

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 4, 42)
            data = root / "data/train"
            train(data, root / "continuous", 2, 5, False)
            train(data, root / "split", 1, 5, False)
            train(data, root / "split", 2, 5, True)
            full = load_model(root / "continuous/model.json")
            split = load_model(root / "split/model.json")
            for key in full:
                np.testing.assert_allclose(split[key], full[key], atol=1e-6)
            with self.assertRaisesRegex(ValueError, "data changed"):
                train(root / "data/val", root / "split", 3, 5, True)


if __name__ == "__main__":
    unittest.main()
