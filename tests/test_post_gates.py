import unittest

import numpy as np

from frayxel.post_gates import inspect, outcomes, selections


class GateTests(unittest.TestCase):
    def test_isolated_rejections_exclude_multiple_failures(self):
        masks = dict(selections(np.array([0, 1, 63, 47, 31, 15, 59])))
        self.assertEqual(masks["visible"].sum(), 7)
        self.assertEqual(masks["distinct"].sum(), 6)
        self.assertEqual(masks["after_limit"].sum(), 4)
        self.assertEqual(masks["after_margin"].sum(), 1)
        np.testing.assert_array_equal(np.flatnonzero(masks["only_failed_cycle"]), [3])
        np.testing.assert_array_equal(np.flatnonzero(masks["only_failed_margin"]), [4])
        np.testing.assert_array_equal(np.flatnonzero(masks["only_failed_faster"]), [6])

    def test_identity_and_distance_are_independent(self):
        hits = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [0, 1]], bool)
        close = np.array([[1, 1], [0, 1], [0, 0], [0, 1], [1, 0]], bool)
        rows = dict(outcomes(np.full(5, 63), hits, close))
        np.testing.assert_array_equal(rows["after_margin"], [5, 2, 1, 1, 1, 2, 3])

    def test_cell_reuse_preserves_per_pixel_labels_and_rejects_missing_texture(self):
        def frame(x):
            labels = np.zeros((4, 960), np.uint8)
            labels[1, x:x+2] = 2
            return None, labels, {2: (2*x, 2, 2*x+3, 3)}

        class Probe:
            sentinel = 731

            def samples(self, a, b, idx):
                np.testing.assert_array_equal(idx, [16])
                data = np.zeros((1, 2, 8))
                data[0, 0, 6] = 8
                data[0, 1, :4] = [47, 240, 0, self.sentinel]
                return data, None

        probe = Probe()
        a, b = frame(18), frame(50)
        rows = dict(inspect(probe, a, b, 400))
        np.testing.assert_array_equal(rows["only_failed_cycle"], [2, 2, 0, 0, 0, 0, 2])
        probe.sentinel = 0
        with self.assertRaisesRegex(RuntimeError, "frayxel_probe"):
            inspect(probe, a, b, 400)
