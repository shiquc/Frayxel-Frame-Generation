import os
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from experiments.coverage.compare import both_directions, shifted_scene, window
from experiments.coverage.diagnose import (
    anchors, coverage, flow_grid, grid_matches, project, regions, reveal, scene, score,
)
from frayxel.gpu import D3D11


class CoverageTests(unittest.TestCase):
    def test_reverse_only_match_and_duplicate_pair(self):
        a = np.zeros((17, 31, 3), np.uint8)
        b = a.copy()
        a[4:6, 4:6] = b[4:6, 20:22] = np.array([[40, 80], [145, 185]])[..., None]
        for step in (4, 8):
            source = np.zeros(((17+step-1)//step, (31+step-1)//step, 4), np.float32)
            trial = source.copy()
            trial[4//step, 20//step, 2] = -16
            expected = [[4], [4], [20], [4]]
            np.testing.assert_array_equal(both_directions(a, b, trial, source, step), expected)
            trial[4//step, 4//step, 0] = 16
            np.testing.assert_array_equal(both_directions(a, b, trial, source, step), expected)
            self.assertEqual(both_directions(a, b, trial, trial, step).shape, (4, 0))

    def test_shifted_motion_and_edge_masks(self):
        frames, labels = shifted_scene(4803, -4, 15, 2)
        field = np.full((90, 160, 4), [60, 8, -60, -8], np.float32)
        for _, hits, pixels in coverage(field, labels, 15, 0, 2):
            self.assertEqual(hits, pixels)
        for _, hits, _ in coverage(field, labels, 15, 0):
            self.assertEqual(hits, 0)
        fg = labels[4] == 2
        np.testing.assert_array_equal(np.roll(frames[0], (8, 60), axis=(0, 1))[fg], frames[4][fg])
        self.assertTrue(all(mask.any() for _, _, mask in window(frames)[1:]))

    def test_block_oracle_aggregates_before_choosing(self):
        truth = np.zeros((9, 10, 3), np.uint8)
        base, trial = truth.copy(), truth.copy()
        base[0, 0, 0], trial[1, 1, 0], trial[8, 9, 0] = 4, 3, 2
        rows, gains = score(truth, base, trial, {"shot": slice(None)}, False)
        self.assertEqual(rows, [("shot", 90, 16, 13, 1, 2)])
        np.testing.assert_array_equal(gains, [[7, 0], [0, -4]])

    def test_labels_partition_cropped_frame_and_reverse(self):
        frames, labels = scene(3721, -4, 15)
        for i in (1, 2, 3):
            masks = regions(labels, -4, i)
            reverse = regions(labels[::-1], 4, 4-i)
            np.testing.assert_array_equal(masks["A_only"], reverse["B_only"])
            self.assertEqual(sum(m.sum() for m in masks.values()), 576*296)
            self.assertEqual(np.max(sum(masks.values())), 1)
            for idx, tag in ((0, "A_only"), (4, "B_only")):
                aligned = np.roll(frames[idx], -4*(i-idx), axis=1)
                np.testing.assert_array_equal(aligned[masks[tag]], frames[i][masks[tag]])

    def test_grid_direction_and_pixel_scale(self):
        _, labels = scene(3721, 0, 5)
        for level in range(5):
            step = 4 << level
            field = np.zeros(((360+step-1)//step, 640//step, 4), dtype=np.float32)
            field[..., 0] = 20
            for tag, hits, pixels in coverage(field, labels, 5, level):
                self.assertEqual(2*hits, pixels)
            field[..., 2] = -20
            for tag, hits, pixels in coverage(field, labels, 5, level):
                self.assertEqual(hits, pixels)

    def test_no_proposals_preserve_static_odd_images(self):
        a = np.full((35, 41, 3), 70, np.uint8)
        base = np.stack([a]*3)
        grid = np.zeros((9, 11, 4), np.float32)
        for matches in (grid_matches(a, a, grid, 4), anchors(a, a)):
            self.assertEqual(len(matches[0]), 0)
            np.testing.assert_array_equal(project(a, a, matches, 4, base), base)
            np.testing.assert_array_equal(reveal(a, a, grid, matches, 4, base), base)

    def test_projection_collision_and_exposed_background(self):
        a = np.zeros((32, 48, 3), np.uint8)
        b = a.copy()
        # Leave room to verify background up to 12 pixels beyond either endpoint.
        a[8:12, 12:16] = b[8:12, 28:32] = 192
        matches = np.array([[12], [8], [28], [8]])
        blank = np.zeros((3, *a.shape), np.uint8)
        output = project(a, b, matches, 4, blank)
        np.testing.assert_array_equal(output[1, 8:12, 20:24], 192)
        duplicate = np.repeat(matches, 2, axis=1)
        np.testing.assert_array_equal(project(a, b, duplicate, 4, blank), blank)
        grid = np.zeros((8, 12, 4), np.float32)
        trail = np.stack([np.maximum(a, b)]*3)
        fixed = reveal(a, b, grid, matches, 4, trail)
        np.testing.assert_array_equal(fixed, blank)
        np.testing.assert_array_equal(reveal(b, a, grid, matches[[2, 3, 0, 1]], 4, trail), fixed[::-1])

    @unittest.skipUnless(os.environ.get("FRAYXEL_FLOW_PROBE"), "Optional D3D11 diagnostic build")
    def test_probe_matches_sdk_and_rejects_invalid_levels(self):
        dll = Path(os.environ["FRAYXEL_FLOW_PROBE"])
        adapter = int(os.environ.get("FRAYXEL_TEST_ADAPTER", "-1"))
        frames, _ = scene(3721, 0, 5)
        a, b = (np.ascontiguousarray(frames[i][:333, :605]) for i in (0, 4))
        for fast in (False, True):
            options = dict(adapter=adapter, performance=fast, half_flow=fast)
            with patch.dict(os.environ, FRAYXEL_DLL=str(dll.with_name("frayxel_gpu.dll"))):
                with D3D11(**options) as sdk:
                    self.assertFalse(hasattr(sdk.lib, "fxReadFlowGrid"))
                    expected = sdk.interpolate_batch(a, b, 4)
            with patch.dict(os.environ, FRAYXEL_DLL=str(dll)):
                with D3D11(**options) as gpu:
                    with self.assertRaises(RuntimeError):
                        flow_grid(gpu, a.shape, 0)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 4), expected)
                    field = flow_grid(gpu, a.shape, int(fast))
                    self.assertEqual(field.shape, (42, 76, 4) if fast else (84, 152, 4))
                    self.assertTrue(np.isfinite(field).all())
                    self.assertTrue(np.any(field))
                    with self.assertRaises(RuntimeError):
                        flow_grid(gpu, a.shape, 0 if fast else 6)
                    np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 4), expected)
