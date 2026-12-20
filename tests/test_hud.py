import os
from pathlib import Path
import unittest

import cv2
import numpy as np

from experiments.hud.build import NAMES, specialize
from experiments.hud.evaluate import scene, variants
from experiments.side11.bench import rgba


class HudTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("FRAYXEL_HUD"), "Requires dev19 source")
    def test_specialize(self):
        source = (Path(os.environ["FRAYXEL_HUD"]) / "dev19.hlsl").read_text(encoding="utf8")
        for name in NAMES:
            code = specialize(source, name)
            self.assertEqual(code.count("bool colorStroke("), 1)
            self.assertEqual(code.count("if (colorStroke("), 1)
            self.assertEqual(source.count("[numthreads("), code.count("[numthreads("))
            if name in ("ghost", "soft"):
                self.assertEqual(code.count("float3 clean ="), 1)
            else:
                self.assertEqual(source.split("bool nearWhite")[0], code.split("bool nearWhite")[0])
        with self.assertRaises(ValueError):
            specialize(source, "bad")

    @unittest.skipUnless(os.environ.get("FRAYXEL_HUD"), "Set FRAYXEL_HUD to the experiment folder")
    def test_color_and_motion(self):
        root = Path(os.environ["FRAYXEL_HUD"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        frames, areas = scene(7, -96, 3)
        a, b = frames[0], frames[-1]
        left, right = (cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b))
        buf = np.empty((2, *left.shape), np.uint8)
        for fast in (False, True):
            with variants(root, adapter, ["base", "sdk"], fast) as devices:
                gpu = devices["sdk"]
                base = devices["base"].interpolate_batch(a, b, 3)
                output = gpu.interpolate_batch(a, b, 3)
                rgba(gpu, left, right, 3, buf)
                np.testing.assert_array_equal(buf[..., :3], output)
                if fast:
                    np.testing.assert_array_equal(output, base)
                for j, image in enumerate(output):
                    for key in ("red", "green", "cyan", "subtitle", "health"):
                        roi, mask = areas[key]
                        target = frames[j+1][roi][mask].astype(np.int16)
                        before = np.abs(base[j][roi][mask] - target).sum()
                        after = np.abs(image[roi][mask] - target).sum()
                        if not fast:
                            self.assertLess(after, before, (j, key))
                    for key in ("white", "moving", "repeat", "fence", "fade_in", "fade_out"):
                        roi, mask = areas[key]
                        np.testing.assert_array_equal(image[roi][mask], base[j][roi][mask], err_msg=key)
                small = a[:157, :255].copy()
                cut = np.full_like(small, (255, 0, 0))
                np.testing.assert_array_equal(gpu.interpolate_batch(small, cut, 3), np.stack([small, cut]))
                np.testing.assert_array_equal(gpu.interpolate_batch(small, small, 2)[0], small)
