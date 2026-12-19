import os
from pathlib import Path
import unittest

import numpy as np

from experiments.flow17.build import specialize
from experiments.flow17.diagnose import statistics
from experiments.flow17.evaluate import pans, position
from experiments.side11.bench import variants


class Flow17Tests(unittest.TestCase):
    def test_changes_are_isolated(self):
        source = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text()
        before, wide = source.split("#ifdef FX_WIDE_MOTION")
        relative = specialize(source, "relative")
        self.assertTrue(relative.startswith(before))
        self.assertTrue(relative.endswith(wide.split("#endif", 1)[1]))
        self.assertEqual(relative.count("const float trigger = 0.35, penalty = 0.05;"), 2)
        self.assertNotIn("#define FX_PAN_SUPPORT", relative)
        self.assertIn("missVisible", specialize(source, "side"))
        with self.assertRaises(ValueError):
            specialize(source, "unknown")

    def test_cycle(self):
        grid = np.zeros((16, 24, 4), np.float32)
        self.assertEqual(statistics(grid, (64, 96)), (False, 0, 0, 0))
        for step in (4, 8):
            shape = (16*step, 24*step)
            grid[..., 0], grid[..., 2] = step, -step
            cut, motion, mismatch, outside = statistics(grid, shape, step)
            self.assertFalse(cut)
            self.assertEqual(motion, step)
            self.assertEqual(mismatch, 0)
            self.assertAlmostEqual(outside, 1/24)
            grid[..., 2] = step
            self.assertEqual(statistics(grid, shape, step)[2], 1)
            grid.fill(16384 * (step // 4))
            self.assertEqual(statistics(grid, shape, step), (True, None, None, None))
            grid.fill(0)

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW17"), "Set FRAYXEL_FLOW17 to the built probe folder")
    def test_wide_switch(self):
        root = Path(os.environ["FRAYXEL_FLOW17"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        selected = [frames for name, frames in pans(1920) if name == "pan1/336"]
        for fast in (False, True):
            with variants(root, adapter, ("base", "relative"), fast) as devices:
                gpu = devices["relative"]
                for frames in selected:
                    a, b = frames[0], frames[-1]
                    n = len(frames) - 1
                    baseline = devices["base"].interpolate_batch(a, b, n)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, n), baseline)
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 1), 0)
                    result = gpu.interpolate_batch(a, b, n)
                    if not fast:
                        for i, frame in enumerate(result, 1):
                            x, score = position(frame, a)
                            self.assertGreater(score, 0.9)
                            self.assertLessEqual(abs(x - 336*i/n), 1)
                    cut = np.full_like(a, (255, 0, 0))
                    held = np.stack([a if 2*i <= n else cut for i in range(1, n)])
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, cut, n), held)
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 0), 0)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, n), baseline)
