import unittest
from collections import Counter

import numpy as np

from frayxel.block_oracle import block_errors, measure, summary


class BlockOracleTests(unittest.TestCase):
    def test_partial_blocks_and_large_sums(self):
        image = np.full((133, 135, 3), 255, np.uint8)
        target = np.zeros_like(image)
        errors = block_errors(image, target)
        self.assertEqual(errors.shape, (34, 34))
        self.assertEqual(errors[-1, -1], 3 * 3 * 255**2)
        stats = measure(image, target, target)
        self.assertEqual(stats["gain"], image.size * 255**2)
        self.assertEqual(stats["top1"], 12 * 48 * 255**2)

    def test_choose_whole_blocks_and_exclude_losses(self):
        target = np.zeros((40, 40, 3), np.uint8)
        fast, default = target.copy(), target.copy()
        fast[0, 0, 0] = 5
        default[1, 1, 0] = 3
        fast[4, 0, 0] = 2
        default[0, 4, 0] = 9
        result = summary(measure(fast, default, target))
        self.assertEqual(result["default_win_pct"], 2)
        self.assertEqual(result["fast_win_pct"], 1)
        self.assertEqual(result["gain"], 20)
        self.assertEqual(result["oracle_sse"], 9)
        self.assertEqual(result["top1_share_pct"], 80)
        self.assertEqual(result["top5_share_pct"], 100)

    def test_ties_and_per_frame_budgets(self):
        target = np.zeros((40, 40, 3), np.uint8)
        total = Counter()
        total.update(measure(target, target, target))
        self.assertIsNone(summary(total)["top1_share_pct"])
        self.assertIsNone(summary(total)["saved_pct"])
        fast = target.copy()
        fast[:8, 0, 0] = 1
        total.update(measure(fast, target, target))
        self.assertEqual(summary(total)["top1_share_pct"], 50)
        self.assertEqual(summary(total)["default_win_pct"], 1)
