"""No GPU or training dependencies needed for these checks."""
import unittest

import numpy as np

from experiments.sparse48.evaluate import best_discrete
from experiments.sparse48.motion import coordinates, correspondences, two_fields
from experiments.sparse48.pan import pan_vector, propagate
from experiments.sparse48.risk import features, select, tile_sums
from experiments.sparse48.sparse import compose, interpolate, propose, weights
from experiments.sparse48.stress import render


def zero_model(width):
    model = dict(center=np.zeros(width), scale=np.ones(width))
    for i, n in enumerate([width, 1, 1]):
        model[f"w{i}"] = np.zeros((n, 1), "f")
        model[f"b{i}"] = np.zeros(1, "f")
    return model


class SparseTests(unittest.TestCase):
    def test_partial_tiles_and_stable_budget(self):
        area = tile_sums(np.ones((49, 71), np.uint8))
        self.assertEqual(area.sum(), 49*71)
        self.assertEqual(area[-1, -1], 23)
        np.testing.assert_array_equal(select(np.ones((5, 6)), .1), [0, 1, 2])
        for f in (0, -1, 1.1):
            with self.assertRaises(ValueError):
                select(area, f)
        _, xy = coordinates(np.arange(area.size), 71)
        self.assertEqual(len(np.unique(xy.reshape(-1, 2), axis=0)), 72*72)

    def test_static_and_unmatched(self):
        a = np.zeros((49, 71, 3), np.uint8)
        b = a + 45
        self.assertEqual(len(correspondences(a, b)), 0)
        out = interpolate(None, a, a, {}, {})
        np.testing.assert_array_equal(a, out)
        self.assertFalse(np.shares_memory(a, out))
        data = propose(a, b, b, zero_model(14), 1)
        t = weights(data, zero_model(16))
        self.assertTrue((t == 0).all())
        np.testing.assert_array_equal(compose(b, data, t), b)
        self.assertEqual(list(best_discrete(data, a)), [0, 0])

    def test_two_modes_and_distance_limit(self):
        matches = np.array([[12, 12, 9, 0, 1], [12, 12, 9.5, 0, 1],
                            [12, 12, -3, 2, 1]], dtype="f")
        fields, support = two_fields(matches, np.array([[12, 12], [500, 500]], "f"))
        np.testing.assert_allclose(fields[0], [[9.25, 0], [-3, 2]])
        np.testing.assert_allclose(support, [[2, 1], [0, 0]])

    def test_order_source_protection_and_outside_budget(self):
        rng = np.random.default_rng(48)
        a, b, base = rng.integers(0, 256, (3, 51, 73, 3), dtype=np.uint8)
        a[8, 8] = b[8, 8] = 255
        np.testing.assert_array_equal(features(a, b, base)[0], features(b, a, base)[0])
        matches = np.array([[12, 12, 5, -1, 1], [12, 12, 5, -1, 1], [12, 12, -2, 0, 1]], "f")
        data = propose(a, b, base, zero_model(14), .05, matches=matches)
        t = weights(data, zero_model(16))
        self.assertTrue((t.sum(1) <= 1).all())
        self.assertTrue((weights(data, zero_model(16), 1)[:, 2:] == 0).all())
        out = compose(base, data, t)
        np.testing.assert_array_equal(out[8, 8], base[8, 8])
        np.testing.assert_array_equal(out[:, 24:], base[:, 24:])
        np.testing.assert_array_equal(out[24:], base[24:])
        matches[:, 2:4] *= -1
        rev = propose(b, a, base, zero_model(14), .05, matches=matches)
        np.testing.assert_allclose(compose(base, rev, weights(rev, zero_model(16))), out, atol=1)

    def test_oracle_shared_decision(self):
        # Two pixels want opposite endpoints. The pair mean is best for the entire cell.
        old = np.zeros((1, 2, 3), "f")
        row = dict(old=old, xy=np.array([[[0, 0], [1, 0]]]), inside=np.ones((1, 2), bool),
                   delta=np.stack([old+100, old, old+10, old+10], 1))
        target = np.array([[[100, 100, 100], [0, 0, 0]]], np.uint8)
        self.assertEqual(list(best_discrete(row, target)), [15000, 15000])

    def test_global_consensus_and_fallback(self):
        a, y, b = render(48000, 40, False)
        matches = np.array([[x, z, 40, 0, 1] for x in (100, 140, 320, 360)
                            for z in (40, 70, 110, 190, 220, 250)], "f")
        image, mask = propagate(a, b, matches)
        self.assertGreater(mask.sum(), y.shape[0]*300)
        np.testing.assert_array_equal(image[mask], y[mask])
        self.assertIsNone(propagate(a, 255-b, matches))
        self.assertIsNone(pan_vector(matches[:10], a.shape))
        matches[:, 0] = 10
        self.assertIsNone(pan_vector(matches, a.shape))
        matches[:, 2] = 1
        self.assertIsNone(pan_vector(matches, a.shape))
