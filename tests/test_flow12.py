import os
import unittest
from pathlib import Path

import cv2
import numpy as np

from experiments.flow12.build import specialize
from experiments.flow12.inspect_grid import jumps
from experiments.flow12.motion import scene, truth
from experiments.flow12.parents import nearby_errors
from experiments.side11.bench import rgba, variants


NAMES = ("base", "near", "compact", "fraction", "stable", "cross", "reuse")


class Flow12Tests(unittest.TestCase):
    def test_jumps_mark_both_cells_and_both_directions(self):
        field = np.zeros((2, 3, 4), np.float32)
        field[:, 2, 0] = 8
        np.testing.assert_array_equal(jumps(field), [[0, 1, 1], [0, 1, 1]])
        field.fill(0)
        field[1, :, 2:] = [5, 6]
        self.assertFalse(jumps(field).any())
        field[1, :, 3] = 7
        self.assertTrue(jumps(field).all())

    def test_visibility_and_inverse_motion(self):
        first = np.zeros((80, 96), np.uint8)
        first[16:64, 16:48] = 1
        last = np.roll(first, 16, axis=1)
        for reverse in (False, True):
            target, masks = truth([first, last], np.eye(2, 3), np.array([16, 0]), reverse)
            visible = masks["edge"] | masks["interior"]
            self.assertFalse((masks["edge"] & masks["interior"]).any())
            self.assertTrue(visible[4, 5])
            self.assertFalse(visible[4, 3 if reverse else 7])
            np.testing.assert_array_equal(target[4, 5], [-16 if reverse else 16, 0])
            np.testing.assert_array_equal(target[4, 9], [0, 0])

    def test_parent_search_at_odd_size_does_not_wrap(self):
        parent = np.full((2, 3, 2), [3, 4], np.float32)
        parent[1, 2] = 0
        center, best = nearby_errors(parent, np.zeros((3, 5, 2)))
        np.testing.assert_array_equal(center[2], [5, 5, 5, 5, 0])
        np.testing.assert_array_equal(best[0], [5, 5, 0, 0, 0])

    def test_guard_shader_specialization(self):
        shader = (Path(__file__).resolve().parents[1]/"frayxel/midpoint.hlsl").read_text(encoding="utf8")
        for name in NAMES[1:]:
            variant = specialize(shader, name)
            self.assertTrue(variant.startswith("#if defined(FX_HALF_REFINE) && defined(FX_PERFORMANCE)"))
            self.assertIn("#if defined(FX_HALF_REFINE) && !defined(FX_PERFORMANCE)", variant)
            with self.assertRaises(ValueError):
                specialize(shader + shader, name)
        with self.assertRaises(ValueError):
            specialize(shader, "unknown")

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW12"), "Requires independent dev12 DLLs")
    def test_shader_paths(self):
        root = Path(os.environ["FRAYXEL_FLOW12"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "-1"))
        frames = scene(27000)[0]
        a, b = (np.ascontiguousarray(img[:511, :931]) for img in (frames[0], frames[4]))
        small = [cv2.resize(img, (640, 360)) for img in (a, b)]
        left, right = (cv2.cvtColor(img, cv2.COLOR_RGB2RGBA) for img in (a, b))
        for fast in (False, True):
            with variants(root, adapter, NAMES, fast) as gpus:
                small_base = gpus["base"].interpolate_batch(*small, 4)
                for name, gpu in gpus.items():
                    np.testing.assert_array_equal(gpu.interpolate_batch(*small, 4), small_base)
                for n in (2, 3, 4):
                    baseline = gpus["base"].interpolate_batch(a, b, n)
                    for name, gpu in gpus.items():
                        with self.subTest(fast=fast, variant=name, n=n):
                            result = gpu.interpolate_batch(a, b, n)
                            if fast and name not in ("base", "reuse"):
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
