import tempfile
import unittest
from pathlib import Path

import numpy as np

from experiments.motion9.evaluate import methods, project
from experiments.motion9.model import CAP, fit, grid_points, load, predict, propose, save
from experiments.motion9.train import clip, targets


class Motion9Tests(unittest.TestCase):
    def test_hidden_midpoint_and_wrong_motion_are_negative(self):
        labels = [np.zeros((24, 32), np.uint8) for _ in range(5)]
        velocity = np.array([[8.5, -4.25], [0, 0]], np.float32)
        pairs = np.array([[8, 12, 16, 8], [8, 12, 16, 10], [29, 10, 30, 10]])
        good = targets(pairs, labels, velocity)
        np.testing.assert_array_equal(good, [[1, .5, -.25], [0, 0, 0], [0, 0, 0]])
        labels[2][10, 12] = 1
        np.testing.assert_array_equal(targets(pairs, labels, velocity), 0)

    def test_zero_change_preserves_all_three_frames(self):
        a = np.full((39, 47, 3), 137, np.uint8)
        base = np.stack([a]*3)
        for pairs, features in (propose(a, a), grid_points(a, a, np.zeros((10, 12, 4)), 4)):
            self.assertEqual(features.shape, (0, 14))
            np.testing.assert_array_equal(project(a, a, base, pairs, np.empty((0, 2))), base)

    def test_shared_motion_projects_and_reverses(self):
        a = np.zeros((40, 60, 3), np.uint8)
        b = a.copy()
        a[10:15, 10:15] = b[18:23, 26:31] = 180
        base = np.zeros((3, *a.shape), np.uint8)
        pairs = np.array([[12, 12, 28, 20]])
        delta = np.zeros((1, 2), np.float32)
        out = project(a, b, base, pairs, delta)
        for i in (1, 2, 3):
            np.testing.assert_array_equal(out[i-1], np.roll(a, (2*i, 4*i), axis=(0, 1)))
        reverse = project(b, a, base, pairs[:, [2, 3, 0, 1]], -delta)
        np.testing.assert_array_equal(reverse[::-1], out)
        duplicates = project(a, b, base, np.repeat(pairs, 2, axis=0), np.repeat(delta, 2, axis=0))
        np.testing.assert_array_equal(duplicates, base)

    def test_grid_bounds_and_budget(self):
        rng = np.random.default_rng(13)
        a, b = rng.integers(0, 256, (2, 247, 331, 3), dtype=np.uint8)
        for step in (4, 8):
            field = np.full(((247+step-1)//step, (331+step-1)//step, 4),
                            [12, -8, -12, 8], np.float32)
            pairs, x = grid_points(a, b, field, step)
            self.assertEqual(len(pairs), CAP)
            self.assertTrue(np.all(pairs >= 4))
            self.assertTrue(np.all(pairs < [327, 243, 327, 243]))
            self.assertTrue(np.isfinite(x).all())
            np.testing.assert_array_equal(x[:, 1], 0)

    def test_training_export_and_mode_separation(self):
        images, masks, velocity = clip(9005)
        pairs, x = propose(images[0], images[-1])
        self.assertGreater(len(pairs), 0)
        params = fit(x, targets(pairs, masks, velocity), steps=12)
        self.assertEqual(sum(w.size for w in params.values()), 291)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.npz"
            save(path, params)
            restored = load(path)
            with self.assertRaises(ValueError):
                load(path, "grid")
        scores, shifts = predict(restored, x)
        self.assertTrue(np.all((scores >= 0) & (scores <= 1)))
        self.assertTrue(np.all(abs(shifts) <= 1))
        for actual, expected in zip((scores, shifts), predict(params, x)):
            np.testing.assert_array_equal(actual, expected)
        modes = methods(x, scores, shifts)
        np.testing.assert_array_equal(modes[2][1], modes[3][1])
        np.testing.assert_array_equal(modes[2][2], 0)
