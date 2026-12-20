import os
from pathlib import Path
import unittest

import cv2
import numpy as np

from experiments.hud.evaluate import scene
from experiments.side11.bench import rgba, variants
from experiments.visibility.build import GUARD, NAMES, specialize
from experiments.visibility.edges import bands
from frayxel.gpu import D3D11


class VisibilityTests(unittest.TestCase):
    def test_no_new_samples_or_passes(self):
        shader = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for name in NAMES:
            code = specialize(shader, name)
            self.assertIn(GUARD, code)
            self.assertEqual(code == shader, name == "guard")
            self.assertEqual(code.count("float uncertainty ="), int(name == "guard"))
            for marker in ("colorAt(", ".SampleLevel(", "motion(", "[numthreads(", "imageA[", "imageB["):
                self.assertEqual(code.count(marker), shader.count(marker), (name, marker))
            self.assertEqual(code.split("float2 repairPair(")[0], shader.split("float2 repairPair(")[0])
            self.assertEqual(code.split("bool nearWhite(")[1].split("float2 candidates(")[0],
                             shader.split("bool nearWhite(")[1].split("float2 candidates(")[0])
            self.assertEqual(code.split("    raw = left * PHASE.y")[1],
                             shader.split("    raw = left * PHASE.y")[1])
        with self.assertRaises(ValueError):
            specialize(shader, "test")

    def test_separate_inner_outer(self):
        mask = np.zeros((15, 19), bool)
        mask[4:11, 6:13] = True
        zones = bands(mask, 2)
        self.assertEqual(zones["inside"].sum(), 49-9)
        self.assertEqual(zones["outside"].sum(), 121-49)
        self.assertFalse((zones["inside"] & ~mask).any())
        self.assertFalse((zones["outside"] & mask).any())

    @unittest.skipUnless(os.environ.get("FRAYXEL_VISIBILITY"), "Set FRAYXEL_VISIBILITY to the built DLLs")
    def test_sdk_matches_guard(self):
        root = Path(os.environ["FRAYXEL_VISIBILITY"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        frames, _ = scene(7, -96, 3)
        a, b = frames[0], frames[-1]
        for fast in (False, True):
            with (variants(root, adapter, ("guard",), fast) as devices,
                  D3D11(adapter, performance=fast, half_flow=fast) as sdk):
                self.assertTrue(sdk.embedded_shaders)
                for n in (2, 3, 4):
                    expected = devices["guard"].interpolate_batch(a, b, n)
                    np.testing.assert_array_equal(sdk.interpolate_batch(a, b, n), expected)

    @unittest.skipUnless(os.environ.get("FRAYXEL_VISIBILITY"), "Set FRAYXEL_VISIBILITY to the built DLLs")
    def test_gpu(self):
        root = Path(os.environ["FRAYXEL_VISIBILITY"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        frames, areas = scene(7, -96, 3)
        a, b = frames[0], frames[-1]
        small = a[:157, :255].copy()
        cut = np.full_like(small, (255, 0, 0))
        left, right = [cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b)]
        for fast in (False, True):
            with variants(root, adapter, ("base", *NAMES), fast) as gpus:
                for n in (2, 3, 4):
                    ref = gpus["base"].interpolate_batch(a, b, n)
                    buf = np.empty((n-1, *left.shape), np.uint8)
                    for name in NAMES:
                        gpu = gpus[name]
                        out = gpu.interpolate_batch(a, b, n)
                        rgba(gpu, left, right, n, buf)
                        np.testing.assert_array_equal(out, buf[..., :3])
                        if fast:
                            np.testing.assert_array_equal(out, ref)
                        else:
                            self.assertFalse(np.array_equal(out, ref), (name, n))
                            for key in ("red", "green", "cyan", "white"):
                                roi, mask = areas[key]
                                for image, original in zip(out, ref):
                                    # Not all repeated cyan pixels pass the HUD detector.
                                    # Score the entire strokes separately in strokes.py.
                                    exact = mask & (original[roi] == a[roi]).all(axis=2)
                                    self.assertTrue(exact.any())
                                    np.testing.assert_array_equal(image[roi][exact], original[roi][exact])
                                    if key != "cyan" or name == "guard":
                                        np.testing.assert_array_equal(image[roi][mask], original[roi][mask])
                        np.testing.assert_array_equal(gpu.interpolate_batch(small, small, 2)[0], small)
                        np.testing.assert_array_equal(gpu.interpolate_batch(small, cut, 3), [small, cut])
