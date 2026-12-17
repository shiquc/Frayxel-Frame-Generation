import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.grid_oracle import diagnose, evaluate, grid_indices, half_vectors, summary


class GridOracleTests(unittest.TestCase):
    def test_clamped_cells_and_signs(self):
        ids = np.repeat([0, 16 * 21 + 16], 16)
        grid = grid_indices(ids, 21, 21)
        np.testing.assert_equal(grid[0], [0, 0, 8, 0, 168, 0, 16, 0, 336])
        np.testing.assert_equal(grid[1, 1:5], [344, 356, 184, 436])
        vectors = np.array([[[4, 2, -4, -2], [-2, 2, 2, -2]]], dtype=np.float32)
        np.testing.assert_equal(half_vectors(vectors), [[[2, 1], [2, 1], [-1, 1], [-1, 1]]])

    def test_fixed_misses_and_shared_block_decisions(self):
        a = np.zeros((32, 32, 3), np.uint8)
        b = np.zeros_like(a)
        yy, xx = np.mgrid[12:16, 12:16]
        xy = np.column_stack((xx.ravel(), yy.ravel())).astype(np.float32)
        a[12:14, 4:8] = 255
        b[14:16, 20:24] = 255
        target = np.ones((16, 3), np.float32)
        grid = np.zeros((1, 9, 4), np.float32)
        grid[0, 1] = [16, 0, -16, 0]
        missed = np.ones(16, bool)
        locked = np.zeros(16, bool)
        counts = dict(evaluate(a, b, xy, target, target * 0, grid, missed, locked))
        self.assertEqual(counts[2]["still_missing"], 16)
        self.assertEqual(counts[10]["endpoint_only"], 16)
        self.assertEqual(counts[10]["pair_hit"], 0)
        # Choosing a different single endpoint per pixel could be perfect,
        # but the shared decision must incur the mean color error.
        self.assertEqual(counts[10]["any_sse"], 12)
        self.assertEqual(counts[18]["paired_sse"], 12)
        self.assertEqual(summary(counts[18])["covered_pct"], 100)
        reverse = grid[:, :, [2, 3, 0, 1]]
        other = dict(evaluate(b, a, xy, target, target * 0, reverse, missed, locked))
        self.assertEqual(counts, other)

    def test_one_visible_side_and_white_protection(self):
        a = np.zeros((32, 32, 3), np.uint8)
        b = np.zeros_like(a)
        b[:, 8:12] = 255
        yy, xx = np.mgrid[:4, :4]
        xy = np.column_stack((xx.ravel(), yy.ravel())).astype(np.float32)
        target = np.ones((16, 3), np.float32)
        grid = np.zeros((1, 9, 4), np.float32)
        grid[0, 5, 0] = 16
        counts = dict(evaluate(a, b, xy, target, target * 0, grid, np.ones(16, bool), xx.ravel() == 0))
        self.assertEqual(counts[10]["still_missing"], 16)
        self.assertEqual(counts[18]["endpoint_only"], 12)
        self.assertEqual(counts[18]["still_missing"], 4)
        self.assertEqual(counts[18]["any_sse"], 12)
        self.assertEqual(counts[18]["paired_sse"], 48)

    def test_empty_masks_and_gpu_check(self):
        class Probe:
            def samples(self, a, b, ids):
                return np.zeros((len(ids), 2, 8)), np.zeros((len(ids), 3, 3))

            def interpolate(self, a, b, flow_only):
                return a

        black = np.zeros((33, 35, 3), np.uint8)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "bounds.csv"
            totals = diagnose([("still", black, black, black)], Probe(), Probe(), output, blocks=4)
            self.assertEqual(totals[18]["samples"], 64)
            self.assertIsNone(summary(totals[10])["paired_saved_pct"])
            with output.open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows[-1]["covered_pct"], "")
            with self.assertRaisesRegex(RuntimeError, "disagrees"):
                diagnose([("bad", black + 255, black, black)], Probe(), Probe(), output)
            with self.assertRaises(ValueError):
                diagnose([], Probe(), Probe(), output)
