import os
import unittest
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid, scene
from experiments.flow14.build import NAMES, specialize
from experiments.flow14.evaluate import layers
from experiments.side11.bench import rgba, variants


class Flow14Tests(unittest.TestCase):
    def test_isolated_variants(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text()
        self.assertEqual(specialize(source, "base"), source)
        for name in NAMES[1:]:
            code = specialize(source, name)
            self.assertNotRegex(code, r"\bFX_GUARD\b")
            self.assertEqual(code.count("bool useParent"), 1)
            self.assertEqual(code.count("coarsest ? 400 : 200"), 2 if name == "adaptive" else 0)
            self.assertIn("if (!coarsest && max(size.x, size.y) <= 400)", code)
        with self.assertRaises(ValueError):
            specialize(source.replace("int radius =", "int radius="), "choose")
        with self.assertRaises(ValueError):
            specialize(source, "missing")

    def test_synthetic_pan_and_static_foreground(self):
        pan = layers(0, "pan")
        self.assertEqual(len(pan), 5)
        for i, frame in enumerate(pan):
            np.testing.assert_array_equal(frame[128:256, 128:256],
                                          pan[0][128+6*i:256+6*i, 128-19*i:256-19*i])
        still = layers(1, "still")
        np.testing.assert_array_equal(still[0][500:580, 680:760], still[-1][500:580, 680:760])
        self.assertFalse(np.array_equal(still[0], still[-1]))

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW14"), "Set FRAYXEL_FLOW14 to the built probe folder")
    def test_d3d11(self):
        root = Path(os.environ["FRAYXEL_FLOW14"]).resolve()
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "0"))
        frames, _ = scene(3721, -4, 15)
        a, b = frames[0][:-1, :-1].copy(), frames[-1][:-1, :-1].copy()
        cut = np.full_like(a, (255, 0, 0))
        for fast in (False, True):
            with variants(root, adapter, NAMES, fast) as gpus:
                for name, gpu in gpus.items():
                    with self.subTest(fast=fast, name=name):
                        result = gpu.interpolate_batch(a, b, 4)
                        coarse = flow_grid(gpu, a.shape, 4)
                        if name == "base":
                            reference, initial = result, coarse
                        else:
                            np.testing.assert_array_equal(coarse, initial)
                            self.assertTrue(np.any(result != reference))
                        left, right = (cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b))
                        buf = np.empty((3, *left.shape), np.uint8)
                        rgba(gpu, left, right, 4, buf)
                        np.testing.assert_array_equal(result, buf[..., :3])
                        for n in (2, 3, 4):
                            expected = np.stack([a if 2*i <= n else cut for i in range(1, n)])
                            np.testing.assert_array_equal(gpu.interpolate_batch(a, cut, n), expected)
                            np.testing.assert_array_equal(gpu.interpolate_next(cut, n),
                                                          np.broadcast_to(cut, expected.shape))
                        np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 4), result)
