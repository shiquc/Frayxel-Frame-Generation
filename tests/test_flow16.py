import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.flow15.evaluate import scene
from experiments.flow16.build import prepare_variant, specialize
from experiments.flow16.check import misses
from experiments.side11.bench import rgba, variants


class EdgeTests(unittest.TestCase):
    def test_isolation(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text()
        for name in ("edge", "grid"):
            code = specialize(source, name)
            self.assertEqual(code.count("trial + 0.035 < localCost"), 1)
            self.assertIn("defined(FX_FINE_GRID) || defined(FX_SPARSE_GRID)", code)
            self.assertEqual("turnOrigin(id)" in code, name == "edge")
            with TemporaryDirectory() as folder:
                dest = Path(folder)
                (dest / "native").mkdir()
                prepare_variant(dest, name)
                cpp = (dest / "native/gpu.cpp").read_text()
                self.assertIn("if (detectCut) ctx->CSSetShaderResources(0, 2, images);", cpp)
                self.assertIn("settings.passValue = 1;", cpp)

    def test_visible_grid(self):
        grid = np.zeros((135, 240, 4), dtype=np.float32)
        c, cb, s, sb = misses(grid, 8, 1920, 1080, 0, 90)
        self.assertGreater(s, 0)
        self.assertEqual(cb + sb, 0)
        c2, cb, s2, sb = misses(grid, 8, 1920, 1080, 6, 90)
        self.assertLess(s2, s)
        self.assertEqual((cb, sb), (c2, s2))

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW16"), "Set FRAYXEL_FLOW16 to the built probes")
    def test_edge_motion(self):
        root = Path(os.environ["FRAYXEL_FLOW16"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        a, _, _, b = scene(16001, "yaw", 6, 90, 1920)
        for fast in (0, 1):
            with variants(root, adapter, ("base", "grid"), bool(fast)) as gpus:
                for name, gpu in gpus.items():
                    result = gpu.interpolate_batch(a, b, 3)
                    grid = flow_grid(gpu, a.shape, fast)
                    _, _, _, errors = misses(grid, 4 << fast, 1920, 1080, 6, 90)
                    if name == "base":
                        reference, initial = errors, grid
                    else:
                        self.assertLess(errors, reference)
                        center = slice(grid.shape[1]*3//8, grid.shape[1]*5//8)
                        np.testing.assert_array_equal(grid[:, center], initial[:, center])
                        left, right = (cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b))
                        buf = np.empty((2, *left.shape), np.uint8)
                        rgba(gpu, left, right, 3, buf)
                        np.testing.assert_array_equal(result, buf[..., :3])
                    # Check that composition sees both original images after
                    # the camera pass, even across resolution changes.
                    small = a[:127, :255].copy()
                    self.assertTrue(np.all(gpu.interpolate_batch(small, small, 3) == small))
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 3), result)
                cut = np.full_like(a, (255, 0, 0))
                np.testing.assert_array_equal(gpus["grid"].interpolate_batch(a, cut, 3), np.stack([a, cut]))
                for multiplier in (2, 4):
                    np.testing.assert_array_equal(gpus["grid"].interpolate_batch(a, b, multiplier),
                                                  gpus["base"].interpolate_batch(a, b, multiplier))
                for kind in ("pan", "object", "overlay"):
                    first, _, _, last = scene(16002, kind, 1, 100, 960)
                    np.testing.assert_array_equal(gpus["grid"].interpolate_batch(first, last, 3),
                                                  gpus["base"].interpolate_batch(first, last, 3))
