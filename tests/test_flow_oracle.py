import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.flow_oracle import bounds, diagnose, segment_error, summary


class FlowOracleTests(unittest.TestCase):
    def test_shared_rgb_weight_clamped_and_degenerate(self):
        left = np.zeros((3, 3))
        right = np.array([[1., 1., 0.], [.5, 0., 0.], [0., 0., 0.]])
        target = np.array([[1., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        np.testing.assert_allclose(segment_error(left, right, target), [.5, .25, 1.])

    def test_independent_and_joint_weights(self):
        features = np.zeros((3, 2, 8))
        colors = np.tile(np.eye(3), (3, 1, 1))
        target = np.array([[1., 0., 0.], [0., 0., 1.], [.5, .25, .25]])
        flow, errors = bounds(features, colors, target)
        np.testing.assert_allclose(flow, np.tile([.5, .5, 0.], (3, 1)))
        np.testing.assert_allclose(errors["direction"], [0., 1.5, .09375])
        np.testing.assert_allclose(errors["fallback"], [.5, 0., .03125])
        np.testing.assert_allclose(errors["joint"], 0., atol=1e-12)

    def test_hypothetical_changes_cannot_raise_error(self):
        rng = np.random.default_rng(43)
        features = rng.random((512, 2, 8))
        features[:, :, 6:] -= .5
        colors = rng.random((512, 3, 3))
        target = rng.random((512, 3))
        _, errors = bounds(features, colors, target)
        for name in ("direction", "fallback"):
            self.assertTrue(np.all(errors[name] <= errors["flow"] + 1e-12))
            self.assertTrue(np.all(errors["joint"] <= errors[name] + 1e-12))

    def test_empty_edges_and_probe_mismatch(self):
        class Probe:
            def samples(self, a, b, indices):
                return np.zeros((len(indices), 2, 8)), np.zeros((len(indices), 3, 3))

            def interpolate(self, a, b, flow_only):
                return a

        black = np.zeros((32, 32, 3), np.uint8)
        white = np.full_like(black, 255)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "oracle.csv"
            frames = [("black", black, black, black), ("white", black, white, black)]
            totals = diagnose(frames, Probe(), output, samples=12)
            self.assertEqual(totals["frame"]["samples"], 24)
            self.assertEqual(totals["frame"]["flow"], 36)
            self.assertIsNone(summary(totals["moving_edge"])["joint_saved_pct"])
            with output.open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[-1]["joint_saved_pct"], "")
            self.assertEqual(rows[-2]["name"], "ALL")
            with self.assertRaisesRegex(RuntimeError, "disagrees"):
                diagnose([("bad", white, black, white)], Probe(), output)
            self.assertRaises(ValueError, diagnose, frames, Probe(), output, samples=65537)
