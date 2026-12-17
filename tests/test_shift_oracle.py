import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.shift_oracle import RADII, coverage, diagnose, edge_changes, endpoints, shared_error, summary


class ShiftOracleTests(unittest.TestCase):
    def test_shared_choices_follow_spatial_tiles(self):
        # Left and right halves require different shifts. Row-major groups of
        # four consecutive entries would mix the halves.
        mask = np.arange(16) % 4 < 2
        costs = np.column_stack((mask, ~mask)).astype(float)
        self.assertEqual(shared_error(costs, 1), 0)
        self.assertEqual(shared_error(costs, 2), 0)
        self.assertEqual(shared_error(costs, 4), 8)
        costs[0] = costs[0, ::-1]
        self.assertEqual(shared_error(costs, 2), 1)
        with self.assertRaises(ValueError):
            shared_error(costs, 3)

    def test_opposite_sampling_and_invalid_border(self):
        a = np.zeros((8, 8, 3), np.uint8)
        b = np.zeros_like(a)
        a[2, 1] = b[2, 5] = 255
        xy = np.tile([3, 2], (16, 1))
        xy[0] = [0, 2]
        displacement = np.tile([1, 0], (16, 1))
        choices = list(endpoints(a, b, xy, displacement))
        swapped = list(endpoints(b, a, xy, -displacement))
        self.assertEqual(len(choices), 17)
        self.assertEqual(choices[5][0], 1)
        self.assertFalse(choices[5][3][0])
        self.assertTrue(choices[5][4][0])
        np.testing.assert_equal(choices[5][1][1:], 1.)
        np.testing.assert_equal(choices[5][1], swapped[6][2])

    def test_coverage_excludes_good_pixels_and_prioritizes_pairs(self):
        miss = np.array([True, True, True, True, False])
        pair = np.array([True, True, False, False, False])
        single = np.array([True, False, True, False, False])
        result = coverage(miss, pair, single, np.arange(5))
        self.assertEqual(result, dict(pair_hit=2, endpoint_only=1, neither=1, neither_sse=3))

    def test_edge_turnover_and_tolerance(self):
        target = np.zeros((32, 32, 3), np.uint8)
        target[:, 8:24] = 255
        before = np.zeros_like(target)
        after = np.zeros_like(target)
        before[:, 10:] = 255
        after[:, :24] = 255
        changes = edge_changes(target, before, after)
        self.assertEqual(changes["reference"], 64)
        self.assertEqual(changes["recovered"], 32)
        self.assertEqual(changes["lost"], 32)
        self.assertEqual(changes["missed_after"], changes["missed_before"])
        self.assertEqual(edge_changes(target, before, target)["missed_after"], 0)

    def test_cumulative_bounds_and_no_errors(self):
        class Probe:
            def samples(self, a, b, ids):
                return np.zeros((len(ids), 2, 8)), np.zeros((len(ids), 3, 3))

            def interpolate(self, a, b, flow_only):
                return np.zeros_like(a)

        black = np.zeros((33, 35, 3), np.uint8)
        image = black.copy()
        image[:, 8:24] = 180
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "test.csv"
            groups, changes = diagnose([("one", image, image, image)], Probe(), output, candidate=Probe())
            self.assertEqual(changes["recovered"], 0)
            self.assertEqual(list(groups), list(RADII))
            self.assertEqual(groups[0]["samples"], 32 * 32)
            self.assertEqual(groups[1]["pair_hit"], groups[1]["both_miss"])
            self.assertNotIn("pair_hit", groups[2])
            white = np.full_like(image, 255)
            protected, _ = diagnose([("hud", white, white, white)], Probe(), output)
            self.assertEqual(protected[1]["neither"], protected[1]["both_miss"])
            last = float("inf")
            for counts in groups.values():
                self.assertLessEqual(counts["pixel_sse"], counts["tile2_sse"])
                self.assertLessEqual(counts["tile2_sse"], counts["tile4_sse"])
                self.assertLessEqual(counts["tile4_sse"], last)
                last = counts["tile4_sse"]
            groups, _ = diagnose([("black", black, black, black)], Probe(), output)
            self.assertIsNone(summary(groups[4])["pixel_saved_pct"])
            with output.open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[-1]["edge_best_saved_pct"], "")
            self.assertNotIn("recovered", rows[-1])
