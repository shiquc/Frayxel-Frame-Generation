import csv
from io import StringIO
from pathlib import Path
import unittest

import numpy as np

from experiments.confidence.build import alternate, specialize
from experiments.confidence.evaluate import errors, score_frame, select, signals, tiles
from experiments.confidence.recover import recover, tracks
from experiments.confidence.trial import bar


class ConfidenceTests(unittest.TestCase):
    def test_probe_changes_only_composer(self):
        shader = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for transform in (specialize, alternate):
            result = transform(shader)
            self.assertEqual(result.split("    // Reuse the initial warp")[0],
                             shader.split("    // Reuse the initial warp")[0])
            self.assertEqual(result.count("[numthreads("), shader.count("[numthreads("))
            with self.assertRaises(ValueError):
                transform("incompatible source")
        self.assertIn("float3(geo, photo, a.f1.z)", specialize(shader))
        self.assertNotIn("localMotion", specialize(shader))
        self.assertIn("localMotion", alternate(shader))

    def test_budget_and_ties(self):
        x = np.array([8, 6, 6, 6, 0])
        np.testing.assert_allclose(select(x, 0.4), [1, 1/3, 1/3, 1/3, 0])
        np.testing.assert_allclose(select(np.zeros((135, 240))), 0.2)
        with self.assertRaises(ValueError):
            select(x, 0)
        with self.assertRaises(ValueError):
            tiles(np.zeros((16, 15)))

    def test_reference_is_only_used_to_grade(self):
        frame = np.zeros((8, 40, 3), np.uint8)
        frame[0, 1] = [32, 0, 0]
        frame[0, 2] = [0, 33, 0]
        masks = errors(frame, np.zeros_like(frame))
        self.assertEqual(masks[0].sum(), 1)
        probe = np.zeros_like(frame)
        probe[:, :8, 1] = 40
        probe[:, 8:16, 0] = 255
        buf = StringIO()
        score_frame(csv.writer(buf), (), signals(probe), masks, {})
        rows = {r[1]: r[2:] for r in csv.reader(StringIO(buf.getvalue()))}
        self.assertEqual(float(rows["color"][5]), 1)
        self.assertEqual(float(rows["geometry"][5]), 0)
        self.assertAlmostEqual(float(rows["change"][5]), 0.2)
        self.assertEqual(float(rows["mixed"][1]), 64)

    def test_fully_explained_static_content(self):
        im = np.full((72, 128, 3), 45, np.uint8)
        grid = np.zeros((18, 32, 4), np.float32)
        self.assertEqual(list(tracks(im, im, grid)), [])
        original = np.stack([im, im])
        for result in recover(im, im, grid, original):
            np.testing.assert_array_equal(result, original)

    def test_second_layer_against_known_background(self):
        frames = bar()
        grid = np.full((90, 160, 4), [48, 0, -48, 0], dtype=np.float32)
        original = np.stack(frames[1:-1])
        original[1, 70:290, 414:418] = 0
        original[1, 70:290, 446:450] = (255, 202, 26)
        before = original.copy()
        placed, clean = recover(frames[0], frames[-1], grid, original)
        np.testing.assert_array_equal(original, before)
        self.assertGreater(np.count_nonzero(placed[1, 70:290, 414:418, 0] == 255), 800)
        self.assertLess(np.count_nonzero(clean[1, 70:290, 446:450, 0] == 255), 80)
