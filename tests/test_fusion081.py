import csv
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from experiments.fusion081.build import precise_pair, tiled
from experiments.fusion081.report import summarize


class FusionTests(unittest.TestCase):
    def test_precise_pair(self):
        shader = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        self.assertNotIn("FX_PROBE_COORD", shader)
        source = precise_pair(shader)
        self.assertEqual(source.count("FX_PROBE_COORD float2 "), 3)
        self.assertEqual(tiled(source), precise_pair(tiled(shader)))
        with self.assertRaises(ValueError):
            precise_pair(source)

    def test_isolated_pair(self):
        shader = (Path(__file__).resolve().parents[1] / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
        self.assertNotIn("uint columns = size.x / 64;", shader)
        test = tiled(shader)
        self.assertEqual(test.count("uint columns = size.x / 64;"), 1)
        self.assertIn("void composeAt(uint2 id : SV_DispatchThreadID) {\n"
                      "#if !defined(FX_HDR) && !defined(FX_PACK_RGB)", test)
        with self.assertRaises(ValueError):
            tiled("no matching entry point")

    def test_full_and_partial_tiles(self):
        # Every thread keeps its lane within a 16x4 group. Check group
        # coverage, including overhangs where inactive lanes must stay put.
        for w, h in product((32,63,64,65,128,957,1920,2560,3840,3841), (32,33,63,64,483,1080,2160)):
            nx, ny = (w+15)//16, (h+3)//4
            y, x = np.indices((ny,nx))
            active = (x//4 < w//64) & (y//8 < h//32)
            block = y%8 * (w//64) + x//4
            u = np.where(active, block//8 * 4 + x%4, x)
            v = np.where(active, y//8 * 8 + block%8, y)
            self.assertTrue(((u < nx) & (v < ny)).all())
            np.testing.assert_array_equal(np.sort((v*nx+u).ravel()), np.arange(nx*ny))

    def test_reject_unmatched_runs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test-1920-1.csv"
            with path.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow("adapter width height fast rate round tiled flow fusion".split())
                for fast,n,i,k in product(range(2),range(3,7),range(16),range(2)):
                    writer.writerow([1,1920,1080,fast,n,i,k,2,2-k])
            self.assertEqual(list(summarize(path))[0][-3:], [-50, -25, -25])
            with path.open("a") as f:
                f.write("1,1920,1080,0,3,0,1,2,1\n")
            with self.assertRaises(ValueError):
                list(summarize(path))
