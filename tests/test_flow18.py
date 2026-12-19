import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from experiments.flow17.evaluate import pans, position
from experiments.flow18.build import specialize
from experiments.flow18.report import records, summarize
from experiments.side11.bench import variants


class ConsensusTests(unittest.TestCase):
    def test_paired_steps(self):
        header = "case,width,n,method,step,kind,sse,edge,pixels,extra,missing,repeat,cut\n"
        rows = ["pan,1920,2,base,1,enter,100,4,10,0,0,0,0\n",
                "pan,1920,2,base,2,exit,0,6,10,0,0,0,0\n",
                "pan,1920,2,vote,1,enter,10,2,10,0,0,0,0\n",
                "pan,1920,2,vote,2,exit,0,6,10,0,0,0,0\n"]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.csv"
            path.write_text(header + "".join(rows))
            result = next(summarize(records([path])))
            self.assertEqual(result[2:10], [1, 0, 0, "+10.0000", "-20.000%", "-50.000%", "n/a", "+0.000%"])
            for problem in (rows[:-1], rows + rows[-1:], rows + [rows[-1].replace(",2,exit", ",3,exit")]):
                path.write_text(header + "".join(problem))
                with self.assertRaises(ValueError):
                    records([path])

    def test_specialize(self):
        src = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text()
        for name, minimum in (("vote", 5), ("strict", 10)):
            shader = specialize(src, name)
            self.assertNotIn("MIN_SUPPORT", shader)
            self.assertIn(f"if (max(plus, minus) < {minimum}u)", shader)
            self.assertEqual(shader.count("supportedMotion(id, lane)"), 1)
        with self.assertRaises(ValueError):
            specialize(src, "unknown")

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW18"), "Set FRAYXEL_FLOW18 to the built probes")
    def test_direction_and_partial_groups(self):
        root = Path(os.environ["FRAYXEL_FLOW18"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "1"))
        a, _, _, _, b = next(frames for tag, frames in pans(1920)
                              if tag == "pan1/336" and len(frames) == 5)
        for fast in (False, True):
            with variants(root, adapter, ("base", "vote", "strict"), fast) as devices:
                for name in ("vote", "strict"):
                    gpu = devices[name]
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 4),
                                                  devices["base"].interpolate_batch(a, b, 4))
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 1), 0)
                    for direction, left, right in ((1, a, b), (-1, b, a)):
                        for n in (2, 3, 4):
                            for i, frame in enumerate(gpu.interpolate_batch(left, right, n), 1):
                                x, score = position(frame, left)
                                self.assertGreater(score, 0.9)
                                self.assertLessEqual(abs(x - direction*336*i/n), 1)
                    # Repeated/constant frames and partial blocks must all get
                    # through the group barriers without contributing votes.
                    for h, w in ((33, 35), (539, 961), (1079, 1919)):
                        small = a[:h, :w].copy()
                        cut = np.full_like(small, (255, 0, 0))
                        np.testing.assert_array_equal(gpu.interpolate_batch(small, small, 3),
                                                      np.stack([small, small]))
                        np.testing.assert_array_equal(gpu.interpolate_batch(small, cut, 3),
                                                      np.stack([small, cut]))
                    self.assertEqual(gpu.lib.fxSetWideMotion(gpu.handle, 0), 0)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 3),
                                                  devices["base"].interpolate_batch(a, b, 3))
