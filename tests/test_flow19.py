"""Check normally compiled DLLs, without injecting a shader or enabling wide motion."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from experiments.flow17.evaluate import pans, position
from frayxel.gpu import D3D11


@unittest.skipUnless(os.environ.get("FRAYXEL_FLOW19"), "Set FRAYXEL_FLOW19 to the Release folder")
class AutoPanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["FRAYXEL_FLOW19"]).resolve()
        cls.adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        cls.a, _, _, _, cls.b = next(frames for tag, frames in pans(1920)
                                     if tag == "pan1/336" and len(frames) == 5)

    def check_pan(self, result, start, direction, n):
        for i, image in enumerate(result, 1):
            shift, peak = position(image, start)
            self.assertGreater(peak, 0.9)
            self.assertLessEqual(abs(shift - direction * 336 * i / n), 1)

    def test_automatic_and_override(self):
        with patch.dict(os.environ, FRAYXEL_DLL=str(self.root / "frayxel_gpu.dll")):
            for fast, half in ((False, False), (True, True), (True, False), (False, True)):
                with D3D11(self.adapter, performance=fast, half_flow=half) as gpu:
                    self.assertTrue(gpu.embedded_shaders)
                    a, b = self.a, self.b
                    auto = gpu.interpolate_batch(a, b, 3)
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 0), 0)
                    local = gpu.interpolate_batch(a, b, 3)
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 1), 0)
                    wide = gpu.interpolate_batch(a, b, 3)
                    self.assertFalse(np.array_equal(local, wide))
                    np.testing.assert_array_equal(auto, local if fast or half else wide)
                    self.check_pan(wide, a, 1, 3)
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 0), 0)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 3), local)

    def test_backend_pan(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.rgba"
            dst = Path(tmp) / "output.rgba"
            for n, direction in ((2, 1), (3, -1), (4, 1)):
                a, b = (self.a, self.b) if direction > 0 else (self.b, self.a)
                with src.open("wb") as stream:
                    for image in (a, b):
                        cv2.cvtColor(image, cv2.COLOR_RGB2RGBA).tofile(stream)
                for api in ("d3d11", "d3d12", "vk"):
                    exe = self.root / f"sdr_{api}.exe"
                    with self.subTest(backend=api, multiplier=n):
                        if not exe.exists():
                            self.skipTest(f"Build the {api} SDR probe")
                        run = subprocess.run([exe, str(self.adapter), "1920", "1080", "rgba8",
                                              str(n), src, dst], capture_output=True, timeout=60)
                        self.assertEqual(run.returncode, 0, run.stderr)
                        result = np.fromfile(dst, np.uint8).reshape(n-1, 1080, 1920, 4)
                        self.check_pan(result[..., :3], a, direction, n)
