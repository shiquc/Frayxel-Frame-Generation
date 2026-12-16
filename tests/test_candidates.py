import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.candidates import (diagnose, fast_cycle_errors, flow_comparison, minimum_squared_error,
                                 miss_changes, pair_gains, trajectory_gains, warp_misses)
from frayxel.data import write_rgb
from frayxel.model import initialize


class CandidateTests(unittest.TestCase):
    def test_fast_cycles_use_baseline_speed_and_two_valid_directions(self):
        f = np.zeros((5, 2, 8))
        f[:, 0, 3] = [1.5, 1.51, 2, 3, 4]
        f[..., 1] = [[2, 2], [2, 2], [2, 1], [4, 4], [1.1, 3]]
        f[3, 1, 7] = 1
        before = np.arange(1, 6, dtype=float)
        after = np.arange(3, 8, dtype=float)
        for order in ([0, 1], [1, 0]):
            # The masked sample contributes to total fast SSE only.
            errors = fast_cycle_errors(f[:, order], before, after)
            np.testing.assert_array_equal(errors, [4, 2, 14, 7, 11])

    def test_pair_gains_preserve_raw_and_exclude_masked(self):
        colors = np.zeros((4, 3, 3))
        colors[:, 0, 0] = 1
        colors[2, 0] = 0
        weights = np.tile([0.5, 0, 0.5], (4, 1))
        residual = np.zeros((4, 3))
        residual[:, 0] = [0.25, -0.5, 1, 1]
        masked = np.zeros((4, 2), bool)
        masked[3, 1] = True
        # First pixel reaches the target. Second already uses all available A.
        # Third has identical colors. Fourth cannot give any weight to B.
        for order in ([0, 1, 2], [1, 0, 2]):
            gains = pair_gains(colors[:, order], weights[:, order], residual, masked[:, order[:2]])
            np.testing.assert_allclose(gains, [0.0625, -0.25])

    def test_trajectory_partitions_use_baseline_geometry(self):
        features = np.zeros((5, 2, 8))
        features[:, :, 2] = [[1, 0], [1, 2], [3, 4], [2, 2], [0, 0]]
        features[3, 1, 7] = 1
        before = np.array([2., 1., 6., 3., 1.])
        after = np.array([1., 5., 3., 1., 1.])
        for order in ([0, 1], [1, 0]):
            gains = trajectory_gains(features[:, order], before, after)
            np.testing.assert_array_equal(gains, [1, -4, 3, 2])
            self.assertEqual(gains.sum(), before.sum() - after.sum())

    def test_flow_gain_uses_larger_motion_and_signed_error(self):
        features = np.zeros((4, 2, 8))
        features[:, 1, 3] = [0, .5, 2, 4]
        colors = np.zeros((4, 3, 3))
        colors[:, 0] = 1
        target = np.zeros((4, 3))
        fusion_error = np.array([0, 1, .25, .75])
        for order in ([0, 1], [1, 0]):
            result = flow_comparison(features[:, order], colors[:, order + [2]], target, fusion_error)
            np.testing.assert_allclose(result, [3, .75, -.25, .5])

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

    def test_miss_changes_separate_mask_transitions(self):
        old_mask = np.zeros((7, 2), bool)
        new_mask = old_mask.copy()
        old_mask[3, 1] = True
        new_mask[4, 0] = True
        old = np.array([1, 0, 1, 0, 1, 0, 1], bool)
        new = np.array([0, 1, 1, 1, 0, 0, 0], bool)
        self.assertEqual(miss_changes(old, new, old_mask, new_mask), (5, 2, 1, 1, 1))
        self.assertEqual(miss_changes(new, old, new_mask, old_mask), (5, 1, 2, 1, 1))

    def test_fixed_fast_misses_follow_baseline_only(self):
        class Samples:
            def __init__(self, baseline):
                self.baseline = baseline

            def samples(self, a, b, indices):
                features = np.zeros((len(indices), 2, 8), np.float32)
                if self.baseline:
                    features[:, 1, 3] = [2, 1.99, 3, 4]
                    features[1:3, :, 1] = 2
                    features[2, 0, 7] = 1
                colors = np.zeros((len(indices), 3, 3), np.float32)
                if not self.baseline:
                    colors[:] = 50 / 255
                return features, colors

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for value in (0, 100):
                for name in ("a", "mid", "b"):
                    write_rgb(root / str(value) / (name + ".png"), np.full((32, 32, 3), value, np.uint8))
            output = root / "compare.csv"
            diagnose(root, Samples(False), initialize(42), output, 4, baseline=Samples(True))
            with output.open() as stream:
                first, second, total = csv.DictReader(stream)
            self.assertEqual(list(total)[-4:], ["baseline_over24_pixels", "baseline_cycle_fail_pixels",
                                                "cycle_fail_error_pct", "fixed_cycle_fail_gain_pct"])
            self.assertEqual(first["baseline_fast_misses"], "0")
            self.assertFalse(first["fixed_fast_miss_rmse"])
            self.assertFalse(first["fixed_fast_miss_gain_pct"])
            self.assertEqual(total["baseline_fast_misses"], "2")
            self.assertEqual(total["baseline_over24_pixels"], "8")
            self.assertEqual(total["baseline_cycle_fail_pixels"], "2")
            self.assertFalse(first["cycle_fail_error_pct"])
            self.assertFalse(first["fixed_cycle_fail_gain_pct"])
            self.assertAlmostEqual(float(total["cycle_fail_error_pct"]), 25)
            self.assertAlmostEqual(float(total["fixed_cycle_fail_gain_pct"]), 50, places=4)
            self.assertEqual(total["both_valid_pixels"], "6")
            self.assertEqual(total["new_misses"], "3")
            self.assertFalse(first["gain_masked_pct"])
            self.assertAlmostEqual(float(total["gain_0_offtrack_pct"]), 37.5, places=4)
            self.assertAlmostEqual(float(total["gain_masked_pct"]), 12.5, places=4)
            self.assertEqual(total["resolved_misses"], "0")
            self.assertEqual(total["misses_now_unmasked"], "2")
            self.assertAlmostEqual(float(total["baseline_fast_miss_rmse"]), 100, places=4)
            self.assertAlmostEqual(float(second["fixed_fast_miss_rmse"]), 50, places=4)
            self.assertAlmostEqual(float(total["fixed_fast_miss_gain_pct"]), 75, places=4)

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
            self.assertFalse(first["pair_oracle_gain_pct"])
            self.assertNotIn("baseline_cycle_fail_pixels", total)
            self.assertEqual(float(total["pair_equal_gain_pct"]), 0)
            self.assertFalse(first["floor_pct"])
            self.assertFalse(first["both_miss_floor_pct"])
            self.assertFalse(first["both_miss_error_pct"])
            self.assertFalse(first["gain_ge32_pct"])
            self.assertEqual(float(total["gain_lt8_pct"]), 0)
            self.assertEqual(total["flow_rmse"], total["fusion_rmse"])
            self.assertEqual(int(total["both_miss_pixels"]), 64)
            self.assertEqual(float(total["both_miss_error_pct"]), 100)
            self.assertEqual(float(total["both_miss_floor_pct"]), 100)
            self.assertEqual(float(second["minimum_rmse"]), 100)
            self.assertEqual(int(total["pixels"]), 128)
            self.assertAlmostEqual(float(total["fusion_rmse"]), np.sqrt(5000), places=5)
            self.assertEqual(float(total["floor_pct"]), 100)
