import os
import unittest
from pathlib import Path

import cv2
import numpy as np

from experiments.motion10.train import scene
from experiments.side11.bench import rgba, variants
from experiments.side11.build import inject, weights
from experiments.side11.train import COLUMNS


NAMES = ("base", "rule", "ml", "tiny", "bias", "soft")


class Side11Tests(unittest.TestCase):
    def test_tiny_uses_seven_existing_features(self):
        model = dict(w=np.ones((7, 4)), b=np.zeros(4), out=np.ones(4), bias=np.zeros(1))
        code = weights(model)
        self.assertEqual(COLUMNS, (0, 2, 6, 8, 12, 13, 14))
        self.assertEqual([line.split()[2] for line in code.splitlines() if "h +=" in line],
                         ["a.x", "a.z", "b.x", "b.z", "sep", "change", "distanceToSource"])
        self.assertEqual(code.count("score +="), 1)

    def test_injection_is_guarded_and_marker_drift_fails(self):
        shader = (Path(__file__).resolve().parents[1]/"frayxel/midpoint.hlsl").read_text(encoding="utf8")
        text = inject(shader, "rule")
        self.assertIn("defined(FX_HALF_FLOW) && defined(FX_PERFORMANCE)", text)
        self.assertEqual(text.count("rgb = chooseSide("), 1)
        self.assertNotIn("chooseSide", shader)
        with self.assertRaises(ValueError):
            inject(shader.replace("float mismatch", "float other"), "rule")
        with self.assertRaises(ValueError):
            inject(shader, "unknown")

    @unittest.skipUnless(os.environ.get("FRAYXEL_SIDE11"), "Requires independent side11 DLLs")
    def test_shader_paths(self):
        root = Path(os.environ["FRAYXEL_SIDE11"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "-1"))
        frames = scene(23001)
        a, b = [np.ascontiguousarray(x[:237, :433]) for x in (frames[0], frames[4])]
        left, right = [cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b)]
        for fast in (False, True):
            with variants(root, adapter, NAMES, fast) as gpus:
                for n in (2, 3, 4):
                    baseline = gpus["base"].interpolate_batch(a, b, n)
                    for name, gpu in gpus.items():
                        with self.subTest(fast=fast, variant=name, n=n):
                            result = gpu.interpolate_batch(a, b, n)
                            if fast and name != "base":
                                self.assertTrue(np.any(result != baseline))
                            else:
                                np.testing.assert_array_equal(result, baseline)
                            buf = np.empty((n-1, *left.shape), np.uint8)
                            rgba(gpu, left, right, n, buf)
                            np.testing.assert_array_equal(result, buf[..., :3])
                            reverse = gpu.interpolate_batch(b, a, n)[::-1]
                            np.testing.assert_allclose(result, reverse, atol=1)
                            static = gpu.interpolate_batch(a, a, n)
                            np.testing.assert_array_equal(static, np.broadcast_to(a, static.shape))
