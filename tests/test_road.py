import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.data import triplets
from frayxel.post_trials import coarse_indices, coverage, dual_counts, dual_coverage, run, trials
from frayxel.posts import alternate_posts, classify, correspondences, lookup, measure
from frayxel.road import SHOTS, generate, render


class RoadTests(unittest.TestCase):
    def test_reuse_requires_a_nonfinal_pyramid_level(self):
        for width, ceiling in ((800, 800), (640, 800), (960, 300)):
            with self.assertRaisesRegex(ValueError, "coarse level"):
                run("unused.csv", width=width, reuse=ceiling)

    def test_dual_union_counts_overlap_once_and_separates_endpoint_error(self):
        labels = np.array([[2, 0, 0, 0, 2, 0]])
        motions = np.array([[0, 0, 4, 0], [4, 0, 1, 0], [5, 0, 0, 0]])
        xy = np.zeros((3, 2))
        self.assertEqual(dual_counts(xy, xy, np.full(3, 2), labels, motions),
                         [2, 2, 3, 1, 2, 3])

    def test_dual_reverse_swaps_inputs_and_checks_primary(self):
        def frame(x):
            labels = np.zeros((1, 48), np.uint8)
            labels[0, x] = 2
            return x, labels, {2: (2*x, 0, 2*x+1, 1)}

        class Probe:
            def samples(self, a, b, idx):
                data = np.zeros((len(idx), 2, 8))
                data[:, 0, :] = [b-a, 0, a-b, 0] * 2
                return data, None

        a, b = frame(2), frame(34)
        for reverse in (False, True):
            counts = dual_coverage([Probe(), Probe()], a, b, reverse)
            np.testing.assert_array_equal(counts, [1] + [1, 0, 1] * 4)

    def test_fine_trials_follow_grid_and_static_exit(self):
        xy = np.array([[0, 0], [8, 12], [12, 8], [31, 17]])
        # The second trial reads the diagonally opposite coarse cell, clamped at borders.
        np.testing.assert_array_equal(coarse_indices(xy, 32, 18),
                                      [[0, 0, 0, 0], [264, 512, 256, 520],
                                       [264, 16, 272, 8], [536, 280, 536, 280]])
        options = trials(np.array([[3, -2], [30000, 30000]]), np.ones((2, 4, 2)))
        np.testing.assert_array_equal(options[0, :6],
                                      [[0, 0], [3, -2], [4, -2], [2, -2], [3, -1], [3, -3]])
        self.assertTrue(np.all(options[0, 6:] == 1))
        self.assertTrue(np.all(options[1] == 0))

    def test_coverage_separates_extra_trials_from_real_candidates(self):
        def frame(x):
            labels = np.zeros((16, 64), np.uint8)
            labels[4:8, x:x + 2] = 2
            return None, labels, {2: (2*x, 8, 2*x+3, 15)}

        class Probe:
            def __init__(self, axis_only=False):
                self.axis_only = axis_only

            def samples(self, a, b, idx):
                features = np.zeros((len(idx), 2, 8))
                if self.axis_only:
                    features[idx == 16, 0, 4] = 32
                return features, None

        # Use the x neighbour only. Its diagonal counterpart is on the row below.
        a, b = frame(12), frame(44)
        counts = coverage([Probe(), Probe(), Probe(True)], a, b, False)
        np.testing.assert_array_equal(counts, [8, 0, 0, 0, 8, 0, 0, 0, 8])

    def test_post_tracking_preserves_pixels_and_control_geometry(self):
        frame = render("fence", 7.5, 927, 640, track_posts=True)
        rgb, ids, boxes = frame
        control, labels, positions = alternate_posts(frame)
        np.testing.assert_array_equal(rgb, render("fence", 7.5, 927, 640))
        self.assertIs(ids, labels)
        self.assertIs(boxes, positions)
        self.assertTrue(np.any(ids % 4 == 2))
        np.testing.assert_array_equal(np.any(control != rgb, axis=2), ids % 4 == 2)
        xy, mapped, keys = correspondences(frame, frame)
        np.testing.assert_array_equal(xy, mapped)
        np.testing.assert_array_equal(lookup(ids, xy), keys)
        self.assertGreater(len(xy), 100)

    def test_post_identity_and_visibility(self):
        labels = np.array([[2, 4, 6, 8]], np.uint8)
        found = lookup(labels, np.array([[-1, 0], [0, 0], [1, 0], [3, 0], [4, 0]]))
        self.assertEqual(classify(np.full(5, 2, np.uint8), found), (1, 1, 1, 2))
        a = (None, np.array([[2, 2, 2, 0]], np.uint8), {2: (0, 0, 4, 2)})
        b = (None, np.array([[0, 2, 0, 2]], np.uint8), {2: (2, 0, 6, 2)})
        xy, target, _ = correspondences(a, b)
        np.testing.assert_array_equal(xy, [[0, 0], [2, 0]])
        np.testing.assert_array_equal(target, [[1, 0], [3, 0]])

        class Translation:
            def samples(self, left, right, idx):
                features = np.zeros((len(idx), 2, 8))
                features[:, 0, :4] = [1, 0, -1, 0]
                return features, None

        for reverse in (False, True):
            rows = dict(measure(Translation(), a, b, reverse))
            np.testing.assert_array_equal(rows["slow"], [2, 0, 0, 0, 0])
            np.testing.assert_array_equal(rows["fast"], np.zeros(5))

    def test_native_midpoints_and_continuity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sequences"
            generate(root, seed=17, width=320, count=2)
            self.assertEqual({p.name for p in (root / "road").iterdir()}, set(SHOTS))
            for shot in SHOTS:
                first, second = triplets(root / "road" / shot)
                self.assertEqual((first[0], second[0]), ("00001", "00003"))
                self.assertEqual(first[1].shape, (180, 320, 3))
                np.testing.assert_array_equal(first[3], second[1])
                np.testing.assert_array_equal(first[2], render(shot, 1, seed=17, width=320))
                average = (first[1].astype(float) + first[3]) / 2
                self.assertGreater(np.abs(first[2] - average).mean(), 1)
                self.assertFalse(np.array_equal(first[2], render(shot, 1, seed=18, width=320)))
            with self.assertRaisesRegex(ValueError, "new output"):
                generate(root)

    def test_reject_invalid_geometry_and_length(self):
        for args in [("other", 0), ("bend", -1), ("merge", 65), ("bend", 0, -1),
                     ("fence", 0, 1, 321), ("bend", 0, 1, 2048)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                render(*args)
        with tempfile.TemporaryDirectory() as tmp:
            for count in (0, 33):
                with self.assertRaisesRegex(ValueError, "triplets"):
                    generate(Path(tmp) / "invalid", count=count)
