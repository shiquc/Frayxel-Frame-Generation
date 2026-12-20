import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.flow15.evaluate import scene
from experiments.flow16.check import misses
from experiments.layers.build import NAMES, prepare_variant, specialize
from experiments.layers.evaluate import crossing
from experiments.layers.track import locate
from experiments.side11.bench import rgba, variants


class LayerTests(unittest.TestCase):
    def test_isolated_variants(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for name in NAMES:
            code = specialize(source, name)
            self.assertEqual("float4 cellFlow" in code, name == "parent")
            self.assertEqual("turnOrigin(id)" in code, name == "split")
            if name == "parent":
                self.assertNotIn("fitYaw(", code)
                continue
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "native").mkdir()
                prepare_variant(folder, name)
                cpp = (folder / "native/gpu.cpp").read_text(encoding="utf8")
                self.assertIn("turn && detectCut && !first && fine && bundle == &fxshader::standard", cpp)
        with self.assertRaises(ValueError):
            specialize(source, "unknown")

    def test_crossing_is_rigid_and_constant_speed(self):
        for seed, angle in ((16000, 5), (16001, -6), (16002, 6)):
            frames = [np.zeros((540, 960, 3), np.uint8) for _ in range(4)]
            parts = crossing(frames, seed, angle, 90)
            steps = np.diff([roi[1].start for roi, _, _ in parts])
            self.assertTrue(np.all(steps == steps[0]))
            self.assertLess(steps[0] * angle, 0)
            first = frames[0][parts[0][0]]
            for im, (roi, body, tips) in zip(frames, parts):
                self.assertFalse(np.any(body & tips))
                self.assertTrue(body.any() and tips.any())
                np.testing.assert_array_equal(first, im[roi])
                self.assertFalse(im[roi][~(body | tips)].any())

    def test_local_peak(self):
        gray = np.random.default_rng(707).integers(0, 256, (128, 160), np.uint8)
        x, y, score = locate(gray, gray[34:71, 81:118], 71, 40, 20, 12)
        self.assertAlmostEqual(x, 81, delta=0.05)
        self.assertEqual(y, 34)
        self.assertGreater(score, 0.99)

    @unittest.skipUnless(os.environ.get("FRAYXEL_LAYERS"), "Set FRAYXEL_LAYERS to the built probes")
    def test_d3d11(self):
        root = Path(os.environ["FRAYXEL_LAYERS"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        a, _, _, b = scene(16001, "yaw", 6, 90, 1920)
        names = ("base", *NAMES)
        with variants(root, adapter, names, False) as gpus:
            grids = {}
            for name, gpu in gpus.items():
                rgb = gpu.interpolate_batch(a, b, 3)
                grids[name] = flow_grid(gpu, a.shape, 0)
                left, right = [cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in (a, b)]
                buf = np.empty((2, *left.shape), np.uint8)
                rgba(gpu, left, right, 3, buf)
                np.testing.assert_array_equal(rgb, buf[..., :3])
                small = a[:127, :255].copy()
                self.assertTrue(np.all(gpu.interpolate_batch(small, small, 3) == small))
                np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 3), rgb)
                cut = np.full_like(a, (255, 0, 0))
                np.testing.assert_array_equal(gpu.interpolate_batch(a, cut, 3), np.stack([a, cut]))
            np.testing.assert_array_equal(grids["grid"], grids["split"])
            def errors(name):
                return misses(grids[name], 4, 1920, 1080, 6, 90)[3]
            self.assertLess(errors("grid"), errors("base"))
            for n in (2, 4):
                reference = gpus["base"].interpolate_batch(a, b, n)
                for name in ("grid", "split"):
                    np.testing.assert_array_equal(gpus[name].interpolate_batch(a, b, n), reference)
            slow = scene(16000, "yaw", -3, 80, 1920)
            crossing(slow, 16000, -3, 80)
            for frames in (slow, scene(16002, "pan", 3, 100, 1920)):
                reference = gpus["base"].interpolate_batch(frames[0], frames[-1], 3)
                for name in ("grid", "split"):
                    np.testing.assert_array_equal(gpus[name].interpolate_batch(frames[0], frames[-1], 3), reference)
        with variants(root, adapter, ("base", "grid", "split"), True) as gpus:
            ref = gpus["base"].interpolate_batch(a, b, 3)
            for name in ("grid", "split"):
                np.testing.assert_array_equal(gpus[name].interpolate_batch(a, b, 3), ref)
