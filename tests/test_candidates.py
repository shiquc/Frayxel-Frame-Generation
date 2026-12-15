import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.candidates import diagnose, minimum_squared_error, warp_misses
from frayxel.data import write_rgb
from frayxel.model import initialize


class CandidateTests(unittest.TestCase):
    def test_triangle_edge_and_masks(self):
        colors = np.tile([[1, 0, 0], [0, 1, 0], [0, 0, 0]], (5, 1, 1))
        target = np.array([[.2, .5, 0], [.2, .5, 1], [1, 1, 0], [.5, .5, 0], [.5, .5, 0]])
        masked = np.array([[False, False]] * 3 + [[True, False], [True, True]])
        expected = [0, 1, .5, .25, .5]
        for order in ([0, 1], [1, 0]):
            error = minimum_squared_error(colors[:, order + [2]], target, masked[:, order])
            np.testing.assert_allclose(error, expected)

    def test_collinear_and_repeated_vertices(self):
        colors = np.array([[[0, 0, 0], [1, 0, 0], [.5, 0, 0]], [[0, 0, 0]] * 3])
        target = np.array([[.7, .1, 0], [1, 1, 1]])
        result = minimum_squared_error(colors, target, np.zeros((2, 2), bool))
        np.testing.assert_allclose(result, [.01, 3])

    def test_warp_misses_ignore_masked_and_single_errors(self):
        colors = np.zeros((5, 3, 3))
        target = np.repeat(np.array([24, 25, 25, 25, 25])[:, None], 3, axis=1) / 255
        colors[2, 0] = target[2]
        colors[3, 1] = target[3]
        masked = np.zeros((5, 2), bool)
        masked[4, 0] = True
        for order in ([0, 1], [1, 0]):
            actual = warp_misses(colors[:, order + [2]], target, masked[:, order])
            np.testing.assert_array_equal(actual, [False, True, False, False, False])

    def test_report_uses_summed_squared_error(self):
        class Fixed:
            def samples(self, a, b, indices):
                return np.zeros((len(indices), 2, 8), np.float32), np.zeros((len(indices), 3, 3), np.float32)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for value in (0, 100):
                for name in ("a", "mid", "b"):
                    write_rgb(root / str(value) / (name + ".png"), np.full((32, 32, 3), value, np.uint8))
            path = root / "metrics.csv"
            diagnose(root, Fixed(), initialize(42), path, 64)
            with path.open() as f:
                first, second, total = csv.DictReader(f)
            self.assertFalse(first["floor_pct"])
            self.assertFalse(first["both_miss_floor_pct"])
            self.assertFalse(first["both_miss_error_pct"])
            self.assertEqual(int(total["both_miss_pixels"]), 64)
            self.assertEqual(float(total["both_miss_error_pct"]), 100)
            self.assertEqual(float(total["both_miss_floor_pct"]), 100)
            self.assertEqual(float(second["minimum_rmse"]), 100)
            self.assertEqual(int(total["pixels"]), 128)
            self.assertAlmostEqual(float(total["fusion_rmse"]), np.sqrt(5000), places=5)
            self.assertEqual(float(total["floor_pct"]), 100)
