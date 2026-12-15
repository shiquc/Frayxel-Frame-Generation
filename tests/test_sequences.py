import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.data import make_dataset, write_rgb
from frayxel.model import gradients, initialize, load_model
from frayxel.sequences import compare, contour_counts, contours, measure, prepare
from frayxel.train import train


class SequenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec = self.root / "manifest.json"
        self.out = self.root / "prepared"
        self.items = []
        for i, split in enumerate(("train", "val", "test")):
            self.items.append(dict(game=f"game{i}", shot="first", split=split, directory=split,
                                   first=0, last=4, native=True, fps=60, training_allowed=i == 0,
                                   rights="generated fixture", source="test"))
            for j in range(5):
                write_rgb(self.root / split / f"{j:05d}.png", np.full((32, 32, 3), 30*i+j, np.uint8))

    def build(self):
        self.spec.write_text(json.dumps(self.items))
        prepare(self.spec, self.out)

    def test_permissions_and_leakage(self):
        for key, value, reason in [("training_allowed", False, "permission"),
                                   ("native", False, "native"), ("fps", 30, "native"),
                                   ("game", "game1", "multiple splits"), ("shot", "..", "IDs")]:
            with self.subTest(key=key):
                old = self.items[0][key]
                self.items[0][key] = value
                with self.assertRaisesRegex(ValueError, reason):
                    self.build()
                self.items[0][key] = old
        self.items[1]["directory"] = "train"
        with self.assertRaisesRegex(ValueError, "Identical frame"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_repeated_or_missing_frame(self):
        frame = self.root / "val/00003.png"
        frame.write_bytes((frame.parent / "00002.png").read_bytes())
        with self.assertRaisesRegex(ValueError, "Repeated"):
            self.build()
        frame.unlink()
        with self.assertRaises(FileNotFoundError):
            self.build()
        self.assertFalse(self.out.exists())

    def test_continuity_and_shot_reset(self):
        self.items.append(dict(self.items[1], shot="second"))
        self.build()
        report = self.root / "result.csv"

        def run():
            compare(self.out / "val", {"flow": (lambda a, b, model, flow_only: a, None)}, report)

        run()
        with report.open() as f:
            row = list(csv.DictReader(f))[-1]
        self.assertEqual((row["pairs"], row["transitions"]), ("4", "2"))
        self.assertEqual(float(row["temporal_mae"]), 0)
        self.assertFalse(row["moving_mae"])
        self.assertEqual(row["reference_edges"], "0")
        self.assertFalse(row["extra_edge_pct"])
        self.assertFalse(row["missing_edge_pct"])
        write_rgb(self.out / "val/game1/first/00003/a.png", np.zeros((32, 32, 3), np.uint8))
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            run()

    def test_prepared_split_guard(self):
        self.build()
        for folder in (self.root, self.out, self.out / "val", self.out / "test/game2/first"):
            with self.assertRaisesRegex(ValueError, "train split"):
                train(folder, self.root / "model", 1, 42, False)
        train(self.out / "train", self.root / "model", 1, 42, False)

    def test_temporal_peaks_across_shots(self):
        self.items.append(dict(self.items[1], shot="second", first=2, last=6))
        self.items.append(dict(self.items[1], shot="single", last=2))
        for j in (5, 6):
            write_rgb(self.root / f"val/{j:05d}.png", np.full((32, 32, 3), 30+j, np.uint8))
        self.build()

        def vary(a, b, model, flow_only):
            return a + (10 if a[0, 0, 0] == 34 else 0)

        report = self.root / "peaks.csv"
        compare(self.out / "val", {"test": (vary, None)}, report)
        with report.open() as f:
            first, second, single, total = csv.DictReader(f)
        self.assertEqual(float(first["temporal_p95"]), 0)
        self.assertEqual(float(second["temporal_p95"]), 10)
        for column in ("temporal_p95", "temporal_max", "worst_transition_end"):
            self.assertFalse(single[column])
        self.assertEqual(float(total["temporal_mae"]), 5)
        self.assertEqual(float(total["temporal_p95"]), 9.5)
        self.assertEqual(float(total["temporal_max"]), 10)
        self.assertEqual(total["worst_transition_end"], "game1/second/00005")

    def test_edge_tolerance(self):
        image = np.zeros((32, 32, 3), np.uint8)
        image[:, 16:] = 255
        reference = contours(image)
        def shifted(x):
            result = np.zeros_like(image)
            result[:, 16+x:] = 255
            return contour_counts(result, reference)
        self.assertEqual(shifted(2), (0, 0, 32))
        self.assertEqual(shifted(3), (32, 32, 32))
        self.assertEqual(contour_counts(np.zeros_like(image), reference), (0, 32, 32))

    def test_signed_residual(self):
        a = np.zeros((32, 32, 3), np.uint8)
        b = np.full_like(a, 255)
        mask = np.ones(a.shape[:2], bool)
        _, previous = measure(a, b, mask, None)
        values, _ = measure(b, a, mask, previous)
        self.assertEqual(values[4] / values[5], 510)
        self.assertEqual(values[2] / values[3], 255)


class LossTests(unittest.TestCase):
    def test_flow_penalty_and_gradient(self):
        # Equal logits give a one-third raw contribution. It hurts the first
        # sample and helps the second. The penalty is applied before averaging.
        features = np.zeros((2, 2, 8), np.float32)
        colors = np.zeros((2, 3, 3), np.float32)
        colors[:, 2] = 1
        target = np.array([[0, 0, 0], [1, 1, 1]], np.float32)
        params = initialize(42)
        params["bias"].fill(0)
        base, _ = gradients(features, colors, target, params)
        loss, grads = gradients(features, colors, target, params, flow_weight=3)
        self.assertAlmostEqual(loss - base, 1/6, places=6)
        values = []
        for bias in (-0.002, 0.002):
            params["bias"].fill(bias)
            values.append(gradients(features, colors, target, params, flow_weight=3)[0])
        self.assertAlmostEqual(grads["bias"][0], (values[1] - values[0])/0.004, delta=1e-4)

    def test_flow_weight_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "demo", 3, 42)
            data = root / "demo/train"
            for invalid in (-1, float("nan"), float("inf")):
                with self.assertRaisesRegex(ValueError, "finite"):
                    train(data, root, 1, 42, False, flow_weight=invalid)
            train(data, root, 1, 42, False, squared_weight=3, flow_weight=1)
            with self.assertRaisesRegex(ValueError, "flow weight"):
                train(data, root, 2, 42, True, flow_weight=0)
            train(data, root, 2, 42, True)
            train(data, root / "full", 2, 42, False, squared_weight=3, flow_weight=1)
            full = load_model(root / "full/model.json")
            for key, value in load_model(root / "model.json").items():
                np.testing.assert_allclose(value, full[key], atol=1e-6)

    def test_gradient_and_resume(self):
        rng = np.random.default_rng(8)
        features = rng.random((64, 2, 8), dtype=np.float32)
        features[..., 7] = 0
        colors = rng.random((64, 3, 3), dtype=np.float32)
        truth = rng.random((64, 3), dtype=np.float32)
        params = initialize(12)

        def loss():
            return gradients(features, colors, truth, params, 3)

        _, grad = loss()
        for k, arr in params.items():
            idx = np.unravel_index(abs(grad[k]).argmax(), arr.shape)
            original = arr[idx]
            arr[idx] = original + .002
            hi = loss()[0]
            arr[idx] = original - .002
            lo = loss()[0]
            arr[idx] = original
            self.assertAlmostEqual(float(grad[k][idx]), (hi-lo)/.004, delta=1e-4)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "demo", 3, 42)
            data = root / "demo/train"
            for invalid in (-1, float("nan"), float("inf")):
                with self.assertRaisesRegex(ValueError, "finite"):
                    train(data, root, 1, 42, False, squared_weight=invalid)
            train(data, root, 1, 42, False, squared_weight=3)
            with self.assertRaisesRegex(ValueError, "squared weight"):
                train(data, root, 2, 42, True, squared_weight=0)
            train(data, root, 2, 42, True)
            train(data, root / "full", 2, 42, False, squared_weight=3)
            for key, value in load_model(root / "model.json").items():
                np.testing.assert_allclose(value, load_model(root / "full/model.json")[key], atol=1e-6)
