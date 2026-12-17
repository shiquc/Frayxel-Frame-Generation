import tempfile
import unittest
from pathlib import Path

import numpy as np

from frayxel.batch_benchmark import windows
from frayxel.data import write_rgb


class BatchWindowTests(unittest.TestCase):
    def test_join_and_check_shared_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frames = [np.full((32, 36, 3), i, dtype=np.uint8) for i in range(5)]
            for shot in ("game/1", "game/2"):
                for j in (0, 2):
                    for i, name in enumerate(("a", "mid", "b")):
                        write_rgb(root / shot / str(j+1) / (name + ".png"), frames[j+i])
            pairs = list(windows(root, 8))
            self.assertEqual([key for key, _ in pairs], ["game/1/1", "game/2/1"])
            np.testing.assert_array_equal(pairs[0][1], frames)
            write_rgb(root / "game/1/3/a.png", frames[0])
            with self.assertRaisesRegex(ValueError, "Discontinuous"):
                list(windows(root, 1))

    def test_empty_and_bad_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            for limit in (0, 1):
                with self.assertRaises(ValueError):
                    list(windows(directory, limit))
