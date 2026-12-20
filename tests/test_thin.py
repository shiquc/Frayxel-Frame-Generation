import unittest
from pathlib import Path

import numpy as np

from experiments.thin.build import NAMES, specialize
from experiments.thin.evaluate import hits, sequence, stationary
from experiments.thin.projection import filter_background


class ThinMotionTests(unittest.TestCase):
    def test_known_track(self):
        for mode in ("opposite", "offset", "fixed", "diagonal"):
            frames, labels, delta = sequence(7307, 24, -4, mode)
            first = frames[0][labels[0] == 2]
            for i in range(5):
                y, x = np.where(labels[i] == 2)
                self.assertEqual(len(x), 1760)
                np.testing.assert_array_equal(frames[i][y, x], first)
                np.testing.assert_array_equal([x.min(), y.min()],
                    [420 + (0 if mode == "fixed" else 3) + (96 if mode == "opposite" else 0)
                     + i * delta[0] // 4, 70 + i * delta[1] // 4])
            grid = np.broadcast_to(np.r_[delta, -delta], (90, 160, 4))
            self.assertEqual(hits(grid, labels, 0, 2, delta), (3520, 3520))

    def test_all_four_grid_neighbours(self):
        grid = np.zeros((5, 5, 4))
        mask = np.zeros((20, 20), bool)
        mask[8, 8] = True
        self.assertEqual(stationary(grid, mask), 1)
        grid[1, 2, 3] = 1
        self.assertEqual(stationary(grid, mask), 0)

    def test_no_background_without_majority(self):
        pairs = np.array([[0, 10, 4, 10], [1, 10, 20, 10]]).T
        grid = np.zeros((2, 2, 4))
        grid[0, :, 0] = 4
        np.testing.assert_array_equal(filter_background(pairs, grid), pairs)
        grid[1, 0, 0] = 4
        np.testing.assert_array_equal(filter_background(pairs, grid), pairs[:, 1:])

    def test_search_only(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for name in NAMES:
            code = specialize(source, name)
            self.assertEqual(source.count("[numthreads("), code.count("[numthreads("))
            self.assertEqual(source.split("float difference(")[1], code.split("float difference(")[1])
            self.assertEqual(code.count("float2 gridPos = cell + axis"), 1)
