from itertools import product
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import numpy as np

from frayxel.benchmark import load_pairs, main, percentiles, schedule
from frayxel.data import write_rgb
from frayxel.model import GPU_MODEL


class BenchmarkTests(unittest.TestCase):
    def test_candidate_shader_is_independent_of_baseline(self):
        frame = np.zeros((1080, 1920, 4), dtype=np.uint8)
        args = ["benchmark", "pairs", "--baseline-shader", "old.hlsl",
                "--baseline", str(GPU_MODEL), "--adapter", "1", "--csv", "out.csv"]
        modes = (None, "luma8", "luma-mixed")
        for shader, baseline, mode in product((None, Path("experiment.hlsl")), modes, modes):
            extra = ["--candidate-shader", str(shader)] if shader else []
            if baseline:
                extra.append("--baseline-" + baseline)
            if mode:
                extra.append("--candidate-" + mode)
            with patch("sys.argv", args + extra), patch("frayxel.benchmark.load_pairs",
                    return_value=[("pair", frame, frame)]), patch("frayxel.benchmark.D3D11") as gpu:
                # Stop before the first native timestamp query.
                gpu.side_effect = [gpu.return_value, StopIteration]
                with self.assertRaises(StopIteration):
                    main()
                self.assertEqual(gpu.call_args_list, [
                    call(1, shader=Path("old.hlsl"), luma8=baseline == "luma8", luma_mixed=baseline == "luma-mixed"),
                    call(1, shader=shader, luma8=mode == "luma8", luma_mixed=mode == "luma-mixed")])

    def test_counterbalanced_sweeps(self):
        for count in (1, 3, 4):
            for reverse in (False, True):
                orders = list(schedule(count, reverse))
                indices = list(range(count))
                if reverse:
                    indices.reverse()
                self.assertEqual([i for i, _ in orders], indices * 2)
                for i in indices:
                    group = [order for index, order in orders if index == i]
                    self.assertCountEqual(group, [(0, 1, 1, 0), (1, 0, 0, 1)])

    def test_per_sample_total(self):
        stats = percentiles([(1, 4), (4, 1)])
        np.testing.assert_allclose(stats[:, 2], [5, 5])
        self.assertLess(stats[1, 2], stats[1, :2].sum())
        for value in (-1, 0, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "Invalid GPU"):
                percentiles([(1, 2), (value, 2)])

    def test_reject_wrong_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.png", "b.png"):
                write_rgb(root / name, np.zeros((72, 128, 3), dtype=np.uint8))
            with self.assertRaisesRegex(ValueError, "1920x1080"):
                load_pairs(root, 1)
