import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.data import write_rgb
from frayxel.model import difference_gradients, initialize, load_model, predict
from frayxel.train import _spatial_indices, spatial_samples, train


class SpatialTests(unittest.TestCase):
    def test_neighbours_are_unique_in_bounds_and_do_not_wrap(self):
        for h, w in [(32, 35), (77, 131), (132, 64)]:
            checker = (np.indices((h, w)).sum(axis=0) % 2).astype(np.uint8)
            mid = np.repeat(checker[..., None], 3, axis=2)
            uniform = _spatial_indices(mid * 15, np.random.default_rng(5))
            pairs = _spatial_indices(mid * 16, np.random.default_rng(5))
            self.assertEqual(pairs.shape, (1024, 2))
            np.testing.assert_array_equal(uniform, pairs[:512])
            self.assertEqual(len(np.unique(pairs, axis=0)), len(pairs))
            self.assertTrue(np.all((pairs >= 0) & (pairs < w * h)))
            y, x = np.divmod(pairs, w)
            steps = np.stack((np.diff(y).ravel(), np.diff(x).ravel()), axis=1)
            np.testing.assert_array_equal(np.unique(steps, axis=0), [[0, 1], [1, 0]])

    def test_sample_pairs_preserve_feature_colour_and_target_alignment(self):
        class IndexedGPU:
            def samples(self, a, b, indices):
                f = np.zeros((len(indices), 2, 8), np.float32)
                f[:, 0, 0] = indices
                c = np.zeros((len(indices), 3, 3), np.float32)
                c[:, 0] = a.reshape(-1, 3)[indices] / 255
                return f, c

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mid = np.random.default_rng(3).integers(256, size=(48, 64, 3), dtype=np.uint8)
            for name, frame in (("a", 255 - mid), ("mid", mid), ("b", mid)):
                write_rgb(root / (name + ".png"), frame)
            (features, colors, target), _ = spatial_samples(root, 17, IndexedGPU())
            indices = _spatial_indices(mid, np.random.default_rng(17))
            np.testing.assert_array_equal(features[:, :, 0, 0], indices)
            np.testing.assert_allclose(target, mid.reshape(-1, 3)[indices] / 255)
            np.testing.assert_allclose(colors[:, :, 0], 1 - target, atol=1e-7)

    def test_difference_loss_matches_signed_rgb_gradient(self):
        rng = np.random.default_rng(6)
        f = rng.random((8, 2, 2, 8))
        f[..., 7] = 0
        f[0, 0, :, 7] = 1
        c = rng.random((8, 2, 3, 3))
        y = rng.random((8, 2, 3))
        params = {k: v.astype(float) for k, v in initialize(8).items()}
        prediction = predict(f.reshape(-1, 2, 8), c.reshape(-1, 3, 3), params)[0].reshape(y.shape)
        error = np.diff(prediction, axis=1) - np.diff(y, axis=1)
        loss, grads = difference_gradients(f, c, y, params)
        self.assertAlmostEqual(loss, np.sqrt(error ** 2 + 1e-5).mean())
        for key, param in params.items():
            for index in np.ndindex(param.shape):
                value = param[index]
                param[index] = value + 1e-5
                hi = difference_gradients(f, c, y, params)[0]
                param[index] = value - 1e-5
                lo = difference_gradients(f, c, y, params)[0]
                param[index] = value
                self.assertAlmostEqual(grads[key][index], (hi - lo) / 2e-5, delta=1e-7)

    def test_spatial_and_temporal_resume_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data, out = root / "data", root / "run"
            frames = np.random.default_rng(6).integers(256, size=(5, 64, 64, 3), dtype=np.uint8)
            for i in (1, 3):
                for name, frame in zip(("a", "mid", "b"), frames[i-1:i+2]):
                    write_rgb(data / "scene" / f"{i:05d}" / (name + ".png"), frame)
            for invalid in (-1, np.nan, np.inf):
                with self.assertRaisesRegex(ValueError, "Spatial weight"):
                    train(data, out, 1, 5, False, spatial_weight=invalid)
            options = dict(temporal_dir=data, temporal_weight=0.3, spatial_weight=0.1)
            train(data, out, 1, 5, False, **options)
            with self.assertRaisesRegex(ValueError, "spatial weight"):
                train(data, out, 2, 5, True, temporal_dir=data, spatial_weight=0)
            train(data, out, 2, 99, True, temporal_dir=data)
            train(data, root / "full", 2, 5, False, **options)
            meta = json.loads((out / "model.json").read_bytes())["metadata"]
            self.assertEqual(meta["spatial_pairs"], 2048)
            self.assertEqual(meta["spatial_weight"], 0.1)
            full = load_model(root / "full/model.json")
            for key, value in load_model(out / "model.json").items():
                # CPU optical flow can vary by a few float32 ULPs between runs.
                np.testing.assert_allclose(value, full[key], rtol=0, atol=1e-6)
