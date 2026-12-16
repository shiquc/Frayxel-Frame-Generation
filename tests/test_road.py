import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.data import triplets
from frayxel.road import SHOTS, generate, render


class RoadTests(unittest.TestCase):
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
