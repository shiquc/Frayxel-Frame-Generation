import os
import unittest
from pathlib import Path

import cv2
import numpy as np

from experiments.flow15.build import specialize
from experiments.flow15.evaluate import project, scene, sweep
from experiments.side11.bench import rgba, variants


class TurnTests(unittest.TestCase):
    def test_projection(self):
        x = np.array([-640., 0., 640.])
        y = np.array([170., 100., -170.])
        for angle in np.radians([-6., 6.]):
            u, v = project(x, y, 960, angle)
            xx, yy = project(u, v, 960, -angle)
            np.testing.assert_allclose(xx, x, atol=1e-10)
            np.testing.assert_allclose(yy, y, atol=1e-10)
            # Constant angular velocity still bends the image-space trajectory.
            a, _ = project(x, y, 960, -angle/3)
            b, _ = project(x, y, 960, 2*angle/3)
            offset = (2*a+b)/3 - x
            estimate = 2 * angle**2 * x * (1 + (x/960)**2) / 9
            np.testing.assert_allclose(offset, estimate, atol=0.15)

    def test_sweep(self):
        last = None
        turns = 0
        for label, batch in sweep(160):
            if last is not None:
                np.testing.assert_array_equal(last, batch[0][1])
            last = batch[-1][1]
            if label.startswith("reversal"):
                turns += 1
                np.testing.assert_array_equal(batch[0][1], last)
                self.assertFalse(np.array_equal(batch[1][1], last))
        self.assertEqual(turns, 2)

    def test_variants(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text()
        self.assertEqual(specialize(source, "base"), source)
        self.assertNotIn("fitYaw", specialize(source, "arc"))
        code = specialize(source, "yaw")
        self.assertEqual(code.count("fitYaw(p, lane)"), 1)
        self.assertEqual(code.count("warp(origin,"), 2)
        self.assertEqual(specialize(source, "reuse").count("warp(origin, p,"), 2)
        with self.assertRaises(ValueError):
            specialize(source, "invalid")

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW15"), "Set FRAYXEL_FLOW15 to the built probe folder")
    def test_d3d11(self):
        root = Path(os.environ["FRAYXEL_FLOW15"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        for fast in (False, True):
            candidate = os.environ.get("FRAYXEL_TURN", "reuse")
            with variants(root, adapter, ("base", candidate), fast) as devices:
                gpu = devices[candidate]
                for kind in ("yaw", "pan", "overlay", "object"):
                    with self.subTest(fast=fast, kind=kind):
                        frames = scene(15001, kind, 3, 90)
                        a, b = frames[0], frames[-1]
                        actual = gpu.interpolate_batch(a, b, 3)
                        stable = devices["base"].interpolate_batch(a, b, 3)
                        delta = np.abs(actual.astype(np.int16) - stable)
                        if kind == "yaw":
                            self.assertGreater(delta.mean(), 0.1)
                        if kind in ("pan", "object"):
                            self.assertLess(delta.mean(), 0.001)
                        if kind in ("overlay", "object"):
                            np.testing.assert_array_equal(actual[:, 270, 480], 255)
                        left, right = (cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b))
                        buf = np.empty((2, *left.shape), np.uint8)
                        rgba(gpu, left, right, 3, buf)
                        np.testing.assert_array_equal(actual, buf[..., :3])
                a, b = (x[:-1, :-1].copy() for x in (a, b))
                cut = np.full_like(a, (255, 0, 0))
                np.testing.assert_array_equal(gpu.interpolate_batch(a, cut, 3), np.stack([a, cut]))
                for n in (2, 4):
                    diff = gpu.interpolate_batch(a, b, n).astype(np.int16) - devices["base"].interpolate_batch(a, b, n)
                    self.assertLess(np.abs(diff).mean(), 0.001)
