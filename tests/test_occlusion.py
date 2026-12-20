from pathlib import Path
import unittest

import numpy as np

from experiments.occlusion.build import NAMES, specialize
from experiments.occlusion.detail import fingers
from experiments.occlusion.diagnose import feasible
from experiments.occlusion.report import read_scores


class OcclusionTests(unittest.TestCase):
    def test_require_paired_results_including_exit(self):
        rows = [dict(case="test/0", width="640", n="2", step=i, method=method,
                     sse=2-i, extra=0, missing=0, temporal=i)
                for method in ("base", "repair") for i in (1, 2)]
        self.assertEqual(read_scores(rows)[0], [("test/0", 640, 2)])
        for broken in (rows[:-1], rows + [rows[-1]], [rows[0], rows[2]]):
            with self.assertRaises(ValueError):
                read_scores(broken)

    def test_single_weight_across_channels(self):
        a = np.array([[0, 0, 0], [255, 0, 20], [15, 15, 15], [0, 0, 0]], np.float32)
        b = np.array([[255, 255, 255], [0, 255, 20], [15, 15, 15], [20, 20, 20]], np.float32)
        target = np.array([[255, 0, 0], [128, 128, 52], [15, 15, 48], [53, 53, 53]])
        expected = [False, True, False, False]
        np.testing.assert_array_equal(feasible(a, b, target), expected)
        np.testing.assert_array_equal(feasible(b, a, target), expected)

    def test_motion_labels(self):
        frames, masks = fingers(41, 24, -1)
        for i, (skin, gap) in enumerate(masks):
            self.assertFalse(np.any(skin & gap))
            self.assertTrue(skin.any() and gap.any())
            np.testing.assert_array_equal(frames[i][skin], frames[2][masks[2][0]])

    def test_injection(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for name in NAMES:
            code = specialize(source, name)
            self.assertNotEqual(code, source)
            self.assertEqual(source.count("[numthreads("), code.count("[numthreads("))
            self.assertEqual(code.count("if (colorStroke("), 1)
            self.assertEqual(source.split("float repairWeight")[0], code.split("float repairWeight")[0])
        with self.assertRaises(ValueError):
            specialize(source, "unknown")
