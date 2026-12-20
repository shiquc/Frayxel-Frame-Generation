from pathlib import Path
import unittest

import numpy as np

from experiments.direction.build import specialize
from experiments.ownership.build import source
from experiments.ownership.inspect_grid import locate
from experiments.ownership.preview import regression_crop
from experiments.ownership.report import continuity, timing
from experiments.ownership.shared_build import shared


class OwnershipTests(unittest.TestCase):
    def test_probe_only(self):
        sdk = (Path(__file__).resolve().parents[1] / "native/gpu.cpp").read_text(encoding="utf8")
        self.assertNotIn("fxDirection", sdk)
        for name, count in (("full", 1), ("compact", 0), ("guard", 1), ("support", 2)):
            shader = source(name)
            self.assertEqual(shader.count("#define "), count)
            self.assertIn("fxDirection", specialize(sdk, shader))
        with self.assertRaises(KeyError):
            source("unknown")

    def test_shared_probe(self):
        sdk = (Path(__file__).resolve().parents[1] / "native/gpu.cpp").read_text(encoding="utf8")
        probe = shared(sdk, "#define SHARED_FRAME 1\n" + source("support"))
        self.assertIn("s->frames->validPrior = false", probe)
        self.assertIn("UINT(correctionLevel), 1u, {}", probe)
        self.assertIn("frames->validPrior ? frames->prior.srv.Get() : nullptr", probe)
        self.assertLess(probe.index("std::swap(it->flow, frames->spare)"),
                        probe.index("CopyResource(frames->prior.resource.Get()"))
        self.assertNotIn("validPrior", sdk)

    def test_source_coordinates(self):
        grid = np.arange(3*4*4).reshape(3, 4, 4)
        p = (np.array([0, 7, 8]), np.array([0, 8, 15]))
        np.testing.assert_array_equal(locate(grid, p, 1), grid[[0, 0, 1], [0, 1, 1], :2])

    def test_boundary_population(self):
        a = dict(case="gow", frame=1, n=3, mode=0, cells=120, flip=3, speed=5)
        b = dict(a, mode=31, flip=5)
        self.assertEqual(list(continuity([a, b])), [(0, 120, 3, 5), (31, 120, 5, 5)])
        for data in ([a, a], [a, dict(b, cells=100)], [a, dict(b, n=4)]):
            with self.assertRaises(ValueError):
                list(continuity(data))

    def test_paired_timings(self):
        a = dict(adapter="1", width="1920", case="gow", round=0, mode=0, total_ms=2)
        b = dict(a, mode=31, total_ms=2.1)
        self.assertEqual(list(timing([b, a]))[1][-1], 5.0)
        with self.assertRaises(ValueError):
            list(timing([a, dict(b, round=1)]))

    def test_regression_crop(self):
        truth = np.zeros((320, 640, 3), np.uint8)
        test = truth.copy()
        test[20:308, 30:542] = 10
        self.assertEqual(regression_crop([truth], [truth], [test]), (30, 20))
        with self.assertRaises(ValueError):
            regression_crop([truth], [test], [truth])
