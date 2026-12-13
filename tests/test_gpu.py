"""Hardware integration checks. Set FRAYXEL_DLL or build the Windows Release target."""

import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.data import make_dataset, synthetic
from frayxel.__main__ import edge_error
from frayxel.gpu import D3D11
from frayxel.model import load_model, predict
from frayxel.train import train

DLL = Path(os.environ.get("FRAYXEL_DLL", "build/Release/frayxel_gpu.dll"))


@unittest.skipUnless(os.name == "nt" and DLL.is_file(), "D3D11 build required")
class GpuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gpu = D3D11()
        cls.addClassCleanup(cls.gpu.close)

    def test_sample_inference_parity(self):
        model = load_model()
        a, _, b = synthetic(7)
        for width, height in [(253, 141), (32, 32), (256, 144)]:
            left, right = a[:height, :width], b[:height, :width]
            result = self.gpu.interpolate(left, right, model)
            indices = np.arange(width * height)
            features, colors = self.gpu.samples(left, right, indices)
            expected = predict(features, colors, model)[0].reshape(result.shape)
            np.testing.assert_allclose(result, expected * 255, atol=1)
            reverse = self.gpu.interpolate(right, left, model)
            np.testing.assert_allclose(result, reverse, atol=1)
            np.testing.assert_array_equal(self.gpu.interpolate(left, left), left)
            flow = self.gpu.interpolate(left, right, flow_only=True)
            self.assertFalse(np.array_equal(result, flow))
            with self.assertRaises(ValueError):
                self.gpu.samples(left, right, [width * height])

    def test_moving_posts(self):
        # Render three instants independently. A foreground post occludes a
        # different part of the same textured background at each instant.
        y, x = np.indices((144, 256))
        wall = np.stack((25 + (x*3 + y//5) % 112, 64 + (x//10 + y//12) % 2 * 80,
                         60 + (x*2 + y) % 90), axis=2).astype(np.uint8)
        for color in [(16, 13, 10), (252, 249, 246)]:
            for shift in (4, 6):
                with self.subTest(color=color, shift=shift):
                    frames = []
                    for step in (-1, 0, 1):
                        frame = wall.copy()
                        frame[(x - step * shift) % 50 < 12] = color
                        frames.append(frame)
                    a, target, b = frames
                    mid = self.gpu.interpolate(a, b)
                    np.testing.assert_allclose(self.gpu.interpolate(b, a), mid, atol=1)
                    blend = np.rint((a.astype(np.float32) + b) * .5).astype(np.uint8)
                    self.assertLess(edge_error(target, mid)[0], edge_error(target, blend)[0])

    def test_stationary_crosshair(self):
        rng = np.random.default_rng(42)
        a = rng.integers(0, 210, (144, 256, 3), dtype=np.uint8)
        b = np.roll(a, 16, axis=1)
        strokes = np.zeros(a.shape[:2], dtype=bool)
        strokes[72, 118:139] = True
        strokes[62:83, 128] = True
        a[strokes] = b[strokes] = 255
        result = self.gpu.interpolate(a, b)
        np.testing.assert_array_equal(result[strokes], a[strokes])
        features, _ = self.gpu.samples(a, b, np.flatnonzero(strokes))
        self.assertTrue(np.all(features[..., 7] > 0))

    def test_train_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 5, 62)
            data, run = root / "data/train", root / "run"
            train(data, run, 1, 42, False, self.gpu)
            with self.assertRaisesRegex(ValueError, "original training backend"):
                train(data, run, 2, 42, True)
            train(data, run, 2, 42, True, self.gpu)
            train(data, root / "full", 2, 42, False, self.gpu)
            resumed = load_model(run / "model.json")
            full = load_model(root / "full/model.json")
            for key in full:
                np.testing.assert_allclose(resumed[key], full[key], atol=1e-6)
            a, _, b = synthetic(211)
            result = self.gpu.interpolate(a, b, resumed)
            self.assertFalse(np.array_equal(result, self.gpu.interpolate(a, b)))
