"""Hardware integration checks. Set FRAYXEL_DLL or build the Windows Release target."""

import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.data import make_dataset, synthetic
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
