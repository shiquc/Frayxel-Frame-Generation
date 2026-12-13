import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.benchmark import load_pairs, percentiles, schedule
from frayxel.data import write_rgb


class BenchmarkTests(unittest.TestCase):
    def test_counterbalanced_sweeps(self):
        for count in (1, 3, 4):
            for reverse in (False, True):
                orders = list(schedule(count, reverse))
                indices = list(range(count))
                if reverse:
                    indices.reverse()
                self.assertEqual([i for i, _ in orders], indices * 2)
                for i in indices:
                    group = [order for index, order in orders if index == i]
                    self.assertCountEqual(group, [(0, 1, 1, 0), (1, 0, 0, 1)])

    def test_per_sample_total(self):
        stats = percentiles([(1, 4), (4, 1)])
        np.testing.assert_allclose(stats[:, 2], [5, 5])
        self.assertLess(stats[1, 2], stats[1, :2].sum())
        for value in (-1, 0, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "Invalid GPU"):
                percentiles([(1, 2), (value, 2)])

    def test_reject_wrong_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.png", "b.png"):
                write_rgb(root / name, np.zeros((72, 128, 3), dtype=np.uint8))
            with self.assertRaisesRegex(ValueError, "1920x1080"):
                load_pairs(root, 1)
