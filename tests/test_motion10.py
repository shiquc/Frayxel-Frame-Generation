import tempfile
import unittest
from pathlib import Path

import numpy as np

from experiments.motion9.evaluate import project
from experiments.motion10.dense import render
from experiments.motion10.gate import EARLY, FULL, compose, fit, load, preview, save, savings, select
from experiments.motion10.train import scene
from experiments.motion10.visibility import SIZE, decide, options


class GainTests(unittest.TestCase):
    def test_savings_matches_each_subset_with_overlap(self):
        a = np.full((31, 41, 3), 100, np.uint8)
        b = a+16
        pairs = np.array([[6, 8, 22, 12], [22, 12, 6, 8], [7, 25, 15, 17]])
        delta = np.zeros((3, 2), np.float32)
        base = np.full((3, *a.shape), 36, np.uint8)
        refs = np.full_like(base, 90)
        refs[:, 16:] = 30
        edits, features = preview(a, b, base, pairs, delta, np.zeros((3, EARLY), np.float32))
        self.assertEqual(features.shape, (3, FULL))
        gains = savings(base, refs, edits, 3)
        self.assertTrue(gains[0] > 0 and gains[2] < 0)
        self.assertEqual(features[0, EARLY+1], 0)
        np.testing.assert_array_equal(compose(base, edits, np.ones(3, bool)),
                                      project(a, b, base, pairs, delta))
        for bits in range(8):
            keep = (bits & (1 << np.arange(3))) > 0
            pred = compose(base, edits, keep)
            old = (base.astype(np.int32)-refs)**2
            new = (pred.astype(np.int32)-refs)**2
            self.assertEqual((old-new).sum(), gains[keep].sum())

    def test_empty_proposals(self):
        a = np.zeros((35, 43, 3), np.uint8)
        base = np.stack([a]*3)
        edits, x = preview(a, a, base, np.empty((0, 4)), np.empty((0, 2)), np.empty((0, EARLY)))
        self.assertEqual(x.shape, (0, FULL))
        self.assertIs(compose(base, edits, np.zeros(0, bool)), base)

    def test_model_fit_roundtrip(self):
        x = np.zeros((32, EARLY), np.float32)
        x[16:, 0] = 1
        y = np.repeat([-500, 500], 16)
        model = fit(x, y, 200)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.npz"
            save(path, model)
            np.testing.assert_array_equal(select(load(path, EARLY), x), y > 0)
            with self.assertRaises(ValueError):
                load(path, FULL)
        with self.assertRaises(ValueError):
            fit(x, np.zeros_like(y))

    def test_scene_determinism(self):
        frames = scene(23001)
        np.testing.assert_array_equal(frames, scene(23001))
        self.assertEqual(np.shape(frames), (5, 256, 448, 3))
        self.assertFalse(np.array_equal(frames[0], frames[-1]))

    def test_side_conflict_and_time_reversal(self):
        a = np.full((35, 43, 3), 50, np.uint8)
        b = a+100
        base = np.full((3, *a.shape), 100, np.uint8)
        field = np.zeros((9, 11, 4), np.float32)
        model = dict(w=np.zeros((SIZE, 12)), b=np.zeros(12), out=np.zeros(12), bias=np.ones(1))
        # Both endpoints pass. Do not break ties by preferring the first frame.
        np.testing.assert_array_equal(render(a, b, base, field, 4, model), base)
        model["w"][-1, 0] = 1
        model["out"][0] = -2
        model["bias"][0] = .99
        result = render(a, b, base, field, 4, model)
        np.testing.assert_array_equal(result[:, 0, 0, 0], [75, 100, 125])
        np.testing.assert_array_equal(render(b, a, base[::-1], field, 4, model), result[::-1])

    def test_dense_and_sampled_predictions_agree(self):
        rng = np.random.default_rng(5)
        a, b = rng.integers(0, 256, (2, 257, 259, 3), dtype=np.uint8)
        base = np.stack([a, b, a])
        field = rng.normal(size=(33, 33, 4)).astype(np.float32)*8
        model = dict(w=rng.normal(size=(SIZE, 12)), b=rng.normal(size=12),
                     out=rng.normal(size=12), bias=np.zeros(1))
        dense = render(a, b, base, field, 8, model)
        idx = np.array([0, 1, 31999, 32000, 65535, 65536, 257*259-1])
        xy = np.column_stack((idx % 259, idx//259))
        for i, (before, left, right) in enumerate(options(a, b, base, field, 8, xy)):
            m, n = decide(model, left, right)
            before[m], before[n] = left[1][m], right[1][n]
            np.testing.assert_array_equal(dense[i].reshape(-1, 3)[idx], before)
