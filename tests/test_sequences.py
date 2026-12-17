import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from frayxel.data import make_dataset, write_rgb
from frayxel.model import gradients, initialize, load_model, temporal_gradients
from frayxel.sequences import _publish_staging, compare, contour_counts, contours, masked_l1, measure, prepare
from frayxel.train import temporal_samples, train


class PublicationTests(unittest.TestCase):
    @staticmethod
    def locked(code):
        error = PermissionError("busy")
        error.winerror = code
        return error

    @patch("frayxel.sequences.time.sleep")
    def test_transient_windows_lock(self, sleep):
        source, target = Mock(), Mock()
        target.exists.return_value = False
        source.rename.side_effect = [self.locked(5), self.locked(32), None]
        _publish_staging(source, target)
        self.assertEqual(source.rename.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("frayxel.sequences.time.sleep")
    def test_competing_output_is_never_replaced_on_retry(self, sleep):
        source, target = Mock(), Mock()
        target.exists.side_effect = [False, True]
        source.rename.side_effect = self.locked(5)
        with self.assertRaises(FileExistsError):
            _publish_staging(source, target)
        source.rename.assert_called_once_with(target)

    @patch("frayxel.sequences.time.sleep")
    def test_persistent_and_unrelated_errors_propagate(self, sleep):
        for code, calls in ((5, 6), (33, 6), (3, 1)):
            source, target = Mock(), Mock()
            target.exists.return_value = False
            source.rename.side_effect = self.locked(code)
            with self.assertRaises(PermissionError):
                _publish_staging(source, target)
            self.assertEqual(source.rename.call_count, calls)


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

    def test_incremental_split_keeps_historical_games_and_frames(self):
        self.build()
        marker = "frayxel-sequences.lock.json"
        previous = self.out / marker
        extra = self.root / "extra"
        entry = dict(self.items[0], game="new_game", directory="new")
        for i in range(5):
            write_rgb(self.root / "new" / f"{i:05d}.png", np.full((32, 32, 3), 100+i, np.uint8))
        self.spec.write_text(json.dumps([entry]))
        with self.assertRaisesRegex(ValueError, "separate train"):
            prepare(self.spec, extra)
        prepare(self.spec, extra, reference_locks=[previous, previous])
        lock = json.loads((extra / marker).read_bytes())
        self.assertEqual(len(lock["reference_shots"]), 3)
        self.assertEqual(len(lock["shots"]), 1)
        self.assertFalse((extra / "test").exists())
        self.assertTrue((extra / "train/new_game/first/00001/mid.png").is_file())
        for edits, message in [({"game": "game1"}, "multiple splits"),
                               ({"game": "game0"}, "Duplicate shot"),
                               ({"directory": "test", "game": "alias"}, "Identical frame"),
                               ({"training_allowed": False, "game": "other"}, "permission")]:
            with self.subTest(edits=edits):
                self.spec.write_text(json.dumps([dict(entry, **edits)]))
                with self.assertRaisesRegex(ValueError, message):
                    prepare(self.spec, self.root / "third", reference_locks=[extra / marker])
                self.assertFalse((self.root / "third").exists())

    def test_reference_locks_reject_conflicts_and_incomplete_hashes(self):
        self.build()
        original = self.out / "frayxel-sequences.lock.json"
        other = self.root / "other.json"
        lock = json.loads(original.read_bytes())
        shot = lock["shots"][0]
        shot["split"] = "test"
        for reason in ["multiple reference splits", "Identical frame", "Invalid reference"]:
            other.write_text(json.dumps(lock))
            with self.assertRaisesRegex(ValueError, reason):
                prepare(self.spec, self.root / "new", reference_locks=[original, other])
            if reason == "multiple reference splits":
                shot["game"] = "different"
            else:
                shot["rgb_sha256"].pop()

    def test_reference_checks_frame_range_and_consecutive_duplicates(self):
        self.build()
        marker = self.out / "frayxel-sequences.lock.json"
        lock = json.loads(marker.read_bytes())
        shot = lock["shots"][0]
        hashes = shot["rgb_sha256"]
        for edits in [dict(first=-1, last=3), dict(first=99996, last=100000),
                      dict(rgb_sha256=[hashes[1], *hashes[1:]])]:
            with self.subTest(edits=edits):
                lock["shots"][0] = dict(shot, **edits)
                marker.write_text(json.dumps(lock))
                with self.assertRaisesRegex(ValueError, "Invalid reference"):
                    prepare(self.spec, self.root / "extra", reference_locks=[marker])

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
        self.assertEqual(row["moving_edge_pixels"], "0")
        self.assertFalse(row["moving_edge_mae"])
        write_rgb(self.out / "val/game1/first/00003/a.png", np.zeros((32, 32, 3), np.uint8))
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            run()

    def test_masked_rgb_totals_at_720p(self):
        rng = np.random.default_rng(91)
        a, b = rng.integers(0, 256, (2, 720, 1280, 3), dtype=np.uint8)
        mask = rng.choice(np.array([0, 1, 255], np.uint8), a.shape[:2])
        diff = a.astype(np.int16) - b
        expected = np.abs(diff[mask != 0]).sum(dtype=np.int64)
        self.assertEqual(masked_l1(a, b, mask), expected)
        self.assertEqual(masked_l1(diff, -diff, mask), 2 * expected)
        self.assertEqual(masked_l1(a, b, np.zeros_like(mask)), 0)

    def test_moving_edge_error_uses_reference_and_pixel_weights(self):
        report = self.root / "edges.csv"
        target = np.zeros((32, 32, 3), np.uint8)
        target[:, 16:] = 255
        for shot, columns in (("left", [15]), ("right", [15, 16])):
            folder = self.out / "val/game" / shot / "00001"
            a = np.zeros_like(target)
            b = a.copy()
            b[:, columns, 0] = 13
            b[:, 14] = 12  # Inside the band, below the motion threshold.
            b[:, 2] = 255  # Moving, outside the band.
            for name, image in (("a", a), ("mid", target), ("b", b)):
                write_rgb(folder / (name + ".png"), image)
        compare(self.out / "val", {"black": (lambda a, b, model, flow_only: a, None)}, report)
        with report.open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(row["moving_edge_pixels"]) for row in rows], [32, 64, 96])
        self.assertEqual([float(row["moving_edge_mae"]) for row in rows], [0, 127.5, 85])

    def test_temporal_edge_union_and_shot_reset(self):
        report = self.root / "transitions.csv"
        target = np.full((32, 32, 3), 50, np.uint8)
        target[:, 16:] = 200
        for shot, columns in (("moving", [[14, 15], [15, 16]]), ("still", [[], []])):
            a = np.zeros_like(target)
            for index, cols in zip(("00001", "00003"), columns):
                b = a.copy()
                b[:, cols] += 20
                for name, image in (("a", a), ("mid", target), ("b", b)):
                    write_rgb(self.out / "val/game" / shot / index / (name + ".png"), image)
                a = b

        def generate(a, b, model, flow_only):
            return target + 10 if not a.any() else target - 10

        compare(self.out / "val", {"flip": (generate, None)}, report)
        with report.open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(r["moving_edge_transition_pixels"]) for r in rows], [96, 0, 96])
        self.assertEqual([r["moving_edge_temporal_mae"] for r in rows], ["20.00000", "", "20.00000"])

    def test_prepared_split_guard(self):
        self.build()
        for folder in (self.root, self.out, self.out / "val", self.out / "test/game2/first"):
            with self.assertRaisesRegex(ValueError, "train split"):
                train(folder, self.root / "model", 1, 42, False)
        train(self.out / "train", self.root / "model", 1, 42, False)

    def test_temporal_pairing(self):
        folder = self.root / "clips"
        grid = np.arange(96*32*3, dtype=np.uint8).reshape(96, 32, 3)
        for shot, index in (("one", 1), ("one", 5), ("two", 7)):
            for offset, name in enumerate(("a", "mid", "b")):
                write_rgb(folder / shot / f"{index:05d}" / (name + ".png"), grid + index + offset)
        with self.assertRaisesRegex(ValueError, "No consecutive"):
            temporal_samples(folder, 42)
        for offset, name in enumerate(("a", "mid", "b")):
            write_rgb(folder / "two/00009" / (name + ".png"), grid + 9 + offset)
        (features, colors, targets), _, links = temporal_samples(folder, 42)
        self.assertEqual(links, 1)
        self.assertEqual(features.shape[1:], (2, 2, 8))
        self.assertEqual(colors.shape[1:], (2, 3, 3))
        pixels = np.rint(targets * 255).astype(np.uint8)
        np.testing.assert_array_equal(pixels[:, 0] + 2, pixels[:, 1])
        write_rgb(folder / "two/00009/a.png", grid)
        with self.assertRaisesRegex(ValueError, "share an input"):
            temporal_samples(folder, 42)

    def test_temporal_resume_and_splits(self):
        self.build()
        root = self.out / "train"
        out = self.root / "model"
        for invalid in (-1, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "finite"):
                train(root, out, 1, 42, False, temporal_weight=invalid)
        with self.assertRaisesRegex(ValueError, "train split"):
            train(root, out, 1, 42, False, temporal_dir=self.out / "val", temporal_weight=1)
        with self.assertRaisesRegex(ValueError, "temporal-dir"):
            train(root, out, 1, 42, False, temporal_weight=1)
        aux = self.root / "extra"
        rng = np.random.default_rng(8)
        frames = rng.integers(0, 256, (5, 64, 64, 3), dtype=np.uint8)
        for t in (1, 3):
            for name, frame in zip(("a", "mid", "b"), frames[t-1:t+2]):
                write_rgb(aux / "shot" / f"{t:05d}" / (name + ".png"), frame)
        train(root, out, 1, 42, False, temporal_dir=aux, temporal_weight=0.3)
        with self.assertRaisesRegex(ValueError, "temporal weight"):
            train(root, out, 2, 42, True, temporal_dir=aux, temporal_weight=1)
        train(root, out, 2, 42, True, temporal_dir=aux)
        train(root, out / "full", 2, 42, False, temporal_dir=aux, temporal_weight=0.3)
        full = load_model(out / "full/model.json")
        for key, arr in load_model(out / "model.json").items():
            np.testing.assert_allclose(arr, full[key], atol=1e-6)
        write_rgb(aux / "shot/00003/mid.png", frames[0])
        with self.assertRaisesRegex(ValueError, "Temporal training data changed"):
            train(root, out, 3, 42, True, temporal_dir=aux)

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
    def test_temporal_loss_preserves_real_changes(self):
        # The screen changes by 0.5 but the prediction error is constant.
        f = np.zeros((1, 2, 2, 8), np.float32)
        c = np.zeros((1, 2, 3, 3), np.float32)
        c[:, 1] = 0.5
        y = c[:, :, 0] + 0.125
        params = initialize(42)
        stable, _ = temporal_gradients(f, c, y, params)
        self.assertAlmostEqual(stable, np.sqrt(1e-5), places=6)
        c[:, 1] = 0
        changed, _ = temporal_gradients(f, c, y, params)
        self.assertAlmostEqual(changed, np.sqrt(0.25 + 1e-5), places=6)

    def test_temporal_gradient(self):
        rng = np.random.default_rng(42)
        f = rng.random((32, 2, 2, 8), dtype=np.float32)
        f[..., 7] = 0
        c = rng.random((32, 2, 3, 3), dtype=np.float32)
        y = rng.random((32, 2, 3), dtype=np.float32)
        params = initialize(12)
        loss, grad = temporal_gradients(f, c, y, params)
        reverse, _ = temporal_gradients(f[:, ::-1], c[:, ::-1], y[:, ::-1], params)
        self.assertAlmostEqual(loss, reverse)
        for key, arr in params.items():
            idx = np.unravel_index(abs(grad[key]).argmax(), arr.shape)
            original = arr[idx]
            arr[idx] = original + .002
            hi = temporal_gradients(f, c, y, params)[0]
            arr[idx] = original - .002
            lo = temporal_gradients(f, c, y, params)[0]
            arr[idx] = original
            self.assertAlmostEqual(float(grad[key][idx]), (hi-lo)/.004, delta=1e-4)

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
