import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from frayxel.batch_sequence import evaluate, main, summarize, transitions
from frayxel.data import write_rgb


class Linear:
    def interpolate_batch(self, a, b, n):
        return [a + i for i in range(1, n)]


class BatchSequenceTests(unittest.TestCase):
    def test_benchmark_options_preserve_baseline_and_separate_search_from_scale(self):
        with tempfile.TemporaryDirectory() as tmp, patch("frayxel.batch_sequence.D3D11") as gpu:
            frame = np.zeros((32, 32, 3), dtype=np.uint8)
            for name in ("a", "mid", "b"):
                write_rgb(Path(tmp) / "game/shot/1" / (name + ".png"), frame)
            gpu.return_value.__enter__.return_value = Linear()
            for flags in ([], ["--performance"], ["--half-flow", "--luma-float16"],
                          ["--luma-float16", "--performance", "--half-flow"]):
                argv = ["batch_sequence", tmp, str(Path(tmp) / "scores.csv"), *flags]
                with self.subTest(flags=flags), patch("sys.argv", argv), patch("builtins.print"):
                    main()
                    options = gpu.call_args.kwargs
                    self.assertEqual(options["luma8"], "--luma-float16" not in flags)
                    self.assertEqual(options["performance"], "--performance" in flags)
                    self.assertEqual(options["half_flow"], "--half-flow" in flags)

    def test_changes_of_signed_error_and_real_endpoints(self):
        class Perturbed:
            def interpolate_batch(self, a, b, n):
                return [a + 10, a - 10]

        image = np.full((32, 32, 3), 100, dtype=np.uint8)
        mask = np.zeros(image.shape[:2], dtype=np.uint8)
        mask[0, 0] = 255
        window = [(i, image, mask) for i in range(4)]
        rows = list(transitions(Perturbed(), window))
        self.assertEqual([r[3] for r in rows], ["enter", "inner", "exit"])
        self.assertEqual([r[5] for r in rows], [30, 60, 30])
        self.assertEqual([r[6] for r in rows], [0, 0, 0])
        self.assertEqual([r[7] for r in rows], [image.size, image.size, 0])
        self.assertEqual([r[8] for r in rows], [image.size * 100, image.size * 100, 0])

    def test_pool_by_pixels_and_exclude_real_frames_from_psnr(self):
        rows = [("scene", 0, 2, 1, "enter", 1, 6, 0, 6, 6, 0),
                ("scene", 0, 2, 2, "exit", 3, 6, 0, 0, 0, 0)]
        flow, blend = summarize(rows)
        self.assertEqual(flow[:3], (2, "flow", 1))
        self.assertAlmostEqual(flow[3], 20 * np.log10(255))
        self.assertEqual(flow[4], 1)
        self.assertEqual(blend[3:], (np.inf, 0))

    def test_shared_endpoints_and_incomplete_tails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for shot, offset in (("a", 0), ("b", 100)):
                for start in (0, 2, 4):
                    for i, name in enumerate(("a", "mid", "b")):
                        frame = np.full((32, 32, 3), start + i + offset, dtype=np.uint8)
                        write_rgb(root / "game" / shot / str(start + 1) / (name + ".png"), frame)
            rows = list(evaluate(root, Linear()))
            self.assertEqual(len(rows), 2 * (6 + 6 + 4 + 5 + 6))
            self.assertTrue(all(row[-1] is None for row in summarize(rows)))
            self.assertTrue(all(r[5] == r[6] == r[9] == 0 for r in rows))
            self.assertEqual([(r[0], r[1]) for r in rows if r[2:4] == (3, 1)],
                             [("game/a", 0), ("game/a", 3), ("game/b", 0), ("game/b", 3)])
            write_rgb(root / "game/a/3/a.png", frame)
            with self.assertRaisesRegex(ValueError, "Discontinuous"):
                list(evaluate(root, Linear()))

    def test_moving_edges_use_both_real_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = np.zeros((32, 32, 3), dtype=np.uint8)
            mid = image.copy()
            mid[:, 16:] = 255
            for name, frame in zip(("a", "mid", "b"), (image, mid, image)):
                write_rgb(root / "g/s/1" / (name + ".png"), frame)
            enter, leave = evaluate(root, Linear())
            self.assertGreater(enter[5], 0)
            self.assertEqual(enter[5:8], leave[5:8])
