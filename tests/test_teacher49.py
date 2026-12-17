import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np

from experiments.teacher49.hybrid import combine, features
from experiments.teacher49.prepare import prepare
from experiments.teacher49.tiles import spans, tiled
from frayxel.data import write_rgb

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch
    from experiments.teacher49.student import Student, load, predict
    from experiments.teacher49.train import batches, objective


class TeacherTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.flow, self.teacher = np.random.default_rng(490).integers(
            256, size=(4, 97, 155, 3), dtype=np.uint8)

    def test_tiling_identity_and_invalid_callback(self):
        for h, w in ((64, 64), (96, 140), (640, 1088)):
            out = tiled(self.a, self.b, lambda a, b: a, w, h)
            np.testing.assert_array_equal(out, self.a)
        with self.assertRaises(ValueError):
            tiled(self.a, self.b, lambda a, b: a[:-1])
        with self.assertRaises(ValueError):
            spans(100, 0)

    def test_full_hd_grid(self):
        for n, limit in ((1920, 1088), (1080, 640)):
            parts = spans(n, limit)
            self.assertEqual(len(parts), 2)
            total = np.zeros(n)
            for start, end, weights in parts:
                total[start:end] += weights
            np.testing.assert_allclose(total, 1, atol=1e-6)

    def test_hybrid_temporal_invariance_and_conservation(self):
        x = features(self.a, self.b, self.flow, self.teacher)
        np.testing.assert_array_equal(x, features(self.b, self.a, self.flow, self.teacher))
        model = {"mean": 0, "std": 1}
        for i, n in enumerate([20, 1, 1]):
            model[f"w{i}"] = np.zeros((n, 1), "f")
            model[f"b{i}"] = np.zeros(1, "f")
        expected = np.rint((self.flow.astype("f") + self.teacher) / 2)
        np.testing.assert_array_equal(combine(self.flow, self.teacher, x, model), expected)
        np.testing.assert_array_equal(combine(self.flow, self.flow, x, model), self.flow)

    def test_cache_channel_order_and_partition_isolation(self):
        class Fake:
            def interpolate(_, a, b, flow_only):
                self.assertTrue(flow_only)
                return self.flow
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"in"
            output = Path(tmp)/"out"
            for group in ("games", "maze", "maze120", "synthetic", "val"):
                for key, im in (("a", self.a), ("b", self.b), ("mid", self.b), ("teacher", self.teacher)):
                    write_rgb(root/group/"pair"/f"{key}.png", im)
            prepare(root, output, Fake())
            self.assertFalse((output/"val").exists())
            self.assertEqual(len(list(output.rglob("*.npy"))), 4)
            np.testing.assert_array_equal(np.load(output/"maze/000.npy"),
                                          [self.a, self.b, self.flow, self.b, self.teacher])


@unittest.skipUnless(HAS_TORCH, "Optional CPU student")
class StudentTests(unittest.TestCase):
    def test_reload_odd_static_and_protected(self):
        a, b, f = np.random.default_rng(490).integers(256, size=(3, 67, 73, 3), dtype=np.uint8)
        a[11, 11] = b[11, 11] = 255
        model = Student()
        with torch.no_grad():
            model.layers[-2].weight.normal_(std=.1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"model.pt"
            torch.save(model.state_dict(), path)
            out = predict(load(path), a, b, f)
        np.testing.assert_array_equal(predict(model, b, a, f), out)
        np.testing.assert_array_equal(out[11, 11], f[11, 11])
        np.testing.assert_array_equal(predict(model, a, a, f), a)

    def test_crops_and_gradients(self):
        frames = np.random.default_rng(99).integers(256, size=(5, 75, 96, 3), dtype=np.uint8)
        groups = [[frames]]*4
        batch = next(batches(groups, 1))
        torch.testing.assert_close(batch, next(batches(groups, 1)))
        a, b, f, y, t = batch
        model = Student()
        pred = model(a, b, f)
        torch.testing.assert_close(pred, f)
        loss = objective(pred, (y+t)/2)[:, :, 5:-5, 5:-5].mean()
        loss.backward()
        grad = model.layers[-2].weight.grad
        self.assertTrue(torch.isfinite(grad).all())
        self.assertGreater(float(grad.abs().sum()), 0)
