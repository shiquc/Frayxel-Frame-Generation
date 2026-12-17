"""The experimental network is optional for the normal Frayxel test suite."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch

    from experiments.midpoint47.diagnose import optimal_mix
    from experiments.midpoint47.infer import interpolate, load_network
    from experiments.midpoint47.model import Midpoint, warp
    from experiments.midpoint47.train import batch, loss_fn


@unittest.skipUnless(HAS_TORCH, "Optional PyTorch CPU experiment")
class MidpointTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(470)
        self.net = Midpoint()
        self.rng = np.random.default_rng(47)
        self.a, self.b = self.rng.integers(256, size=(2, 49, 71, 3), dtype=np.uint8)

    def test_static_and_input_bounds(self):
        actual = interpolate(self.net, self.a, self.a)
        np.testing.assert_array_equal(actual, self.a)
        self.assertFalse(np.shares_memory(actual, self.a))
        with self.assertRaises(ValueError):
            interpolate(self.net, self.a, self.b[1:])
        with self.assertRaises(ValueError):
            interpolate(self.net, self.a.astype(float), self.b)

    def test_swap_and_reload_on_odd_dimensions(self):
        with torch.no_grad():
            for stage in (self.net.coarse, self.net.fine):
                stage.decoder[-1].weight.normal_(std=.05)
        out = interpolate(self.net, self.a, self.b)
        self.assertEqual(out.shape, self.a.shape)
        self.assertEqual(out.dtype, np.uint8)
        np.testing.assert_allclose(out, interpolate(self.net, self.b, self.a), atol=1)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "model.pt"
            torch.save(self.net.state_dict(), path)
            np.testing.assert_array_equal(out, interpolate(load_network(path), self.a, self.b))

    def test_warp_pixel_units_and_border(self):
        values = torch.arange(20.).reshape(1, 1, 4, 5)
        shift = torch.zeros(1, 2, 4, 5)
        shift[:, 0] = 1
        result = warp(values, shift)
        torch.testing.assert_close(result[:, :, :, :-1], values[:, :, :, 1:])
        torch.testing.assert_close(result[:, :, :, -1], values[:, :, :, -1])

    def test_training_and_direction_order(self):
        rgb = self.rng.integers(256, size=(3, 98, 102, 3), dtype=np.uint8)
        field = np.broadcast_to(np.array([4, 8, -12, 16, .25, .75], np.float16), (24, 25, 6))
        sample = batch([[(rgb, field)]] * 4, self.rng, 3, 96)
        _, _, _, offsets, confidence = sample
        self.assertTrue(torch.all(offsets[:3, 0].abs() == 1))
        self.assertTrue(torch.all(offsets[3:, 0] == -3 * offsets[:3, 0]))
        self.assertTrue(torch.all(confidence[:3] == .25))
        self.assertTrue(torch.all(confidence[3:] == .75))
        loss, _ = loss_fn(self.net, sample, .035)
        loss.backward()
        for stage in (self.net.coarse, self.net.fine):
            grad = stage.decoder[-1].weight.grad
            self.assertTrue(torch.isfinite(grad).all())
            self.assertGreater(grad.abs().sum().item(), 0)

    def test_oracle_clamps_and_handles_equal_endpoints(self):
        u, v = torch.ones(3, 3), torch.zeros(3, 3)
        target = torch.tensor([[-1., .25, 2.]]).expand_as(u)
        torch.testing.assert_close(optimal_mix(u, v, target), target.clamp(0, 1))
        torch.testing.assert_close(optimal_mix(u, u, target), u)
