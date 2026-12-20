"""Hardware integration checks. Set FRAYXEL_DLL or build the Windows Release target."""

import json
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from frayxel.data import make_dataset, synthetic
from frayxel.__main__ import edge_error
from frayxel.gpu import D3D11
from frayxel.model import GPU_MODEL, load_model, predict
from frayxel.motion import motion_triplet
from frayxel.train import train

DLL = Path(os.environ.get("FRAYXEL_DLL", "build/Release/frayxel_gpu.dll"))


@unittest.skipUnless(os.name == "nt" and DLL.is_file(), "D3D11 build required")
class GpuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gpu = D3D11()
        cls.addClassCleanup(cls.gpu.close)

    def test_embedded_shaders(self):
        if not hasattr(self.gpu.lib, "fxUsesEmbeddedShaders"):
            self.skipTest("Requires v0.6.2 shader bundle")
        self.assertTrue(self.gpu.embedded_shaders)
        with D3D11(performance=True) as gpu:
            self.assertTrue(gpu.embedded_shaders)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "midpoint.hlsl"
            with self.assertRaises(RuntimeError):
                D3D11(shader=path)
            src = Path(__file__).resolve().parents[1] / "frayxel" / path.name
            path.write_bytes(src.read_bytes())
            with D3D11(shader=path) as gpu:
                self.assertTrue(gpu.embedded_shaders)
            path.write_bytes(b"#error invalid custom shader")
            with self.assertRaisesRegex(RuntimeError, "invalid custom shader"):
                D3D11(shader=path)

    def test_custom_batch_source_snapshot(self):
        if not hasattr(self.gpu.lib, "fxUsesEmbeddedShaders"):
            self.skipTest("Requires v0.6.2 shader snapshot")
        a, _, b = synthetic(39)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "midpoint.hlsl"
            src = Path(__file__).resolve().parents[1] / "frayxel" / path.name
            path.write_bytes(src.read_bytes() + b"\n// custom source")
            with D3D11(shader=path) as gpu:
                self.assertFalse(gpu.embedded_shaders)
                if hasattr(gpu.lib, "fxSetPixelArt"):
                    self.assertNotEqual(gpu.lib.fxSetPixelArt(gpu.handle, 1), 0)
                if hasattr(gpu.lib, "fxSetWideMotion"):
                    self.assertNotEqual(gpu.lib.fxSetWideMotion(gpu.handle, 1), 0)
                if hasattr(gpu.lib, "fxSetHalfFlow"):
                    self.assertNotEqual(gpu.lib.fxSetHalfFlow(gpu.handle, 1), 0)
                path.write_bytes(b"#error source changed after creation")
                np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 4),
                                              self.gpu.interpolate_batch(a, b, 4))
                if hasattr(gpu.lib, "fxInterpolateRGB"):
                    left, right = gpu._inputs(a, b)
                    rgb = gpu._read_rgb(left, right, 4, (3, *a.shape))
                    np.testing.assert_array_equal(rgb, gpu.interpolate_batch(a, b, 4))
                # Compare embedded paired/sparse searches with the generic
                # shader at the 400/401 half-resolution cutoff and odd edges.
                rng = np.random.default_rng(603)
                for width in (800, 801, 1603):
                    left = rng.integers(0, 256, (257, width, 3), dtype=np.uint8)
                    right = np.roll(left, (3, -17), axis=(0, 1))
                    right[40:155, 117:297] = left[40:155, 117:297]
                    with self.subTest(width=width):
                        for n in (3, 4):
                            np.testing.assert_array_equal(gpu.interpolate_batch(left, right, n),
                                                          self.gpu.interpolate_batch(left, right, n))

    def test_cut_endpoints_and_history(self):
        y, x = np.indices((213, 817))
        a = np.repeat(((x + y) % 32).astype(np.uint8)[..., None], 3, axis=2)
        b = 255 - a
        # Red and dim green have almost equal luma but very different chroma.
        red = np.full_like(a, [255, 0, 0])
        green = np.full_like(a, [0, 130, 0])
        for fast in (False, True):
            with D3D11(performance=fast, half_flow=fast, luma8=fast) as gpu:
                for left, right in ((a, b), (b, a), (red, green)):
                    for n in range(2, 7):
                        expected = [left if 2*i <= n else right for i in range(1, n)]
                        np.testing.assert_array_equal(gpu.interpolate_batch(left, right, n), expected)
                np.testing.assert_array_equal(gpu.interpolate(a, b), a)
                gpu.interpolate_batch(a, b, 4)
                c = b - 16
                after = gpu.interpolate_next(c, 2)
                np.testing.assert_array_equal(after, gpu.interpolate_batch(b, c, 2))
                self.assertTrue(np.any(after != b) and np.any(after != c))
                # A large local change should not freeze a whole frame.
                overlay = a.copy()
                overlay[30:150, 90:240] = 240
                mid = gpu.interpolate_batch(a, overlay, 2)[0]
                self.assertTrue(np.any(mid != a) and np.any(mid != overlay))

    def test_static_shortcut_matches_unmodified_packed_path(self):
        gpu = self.gpu
        if not gpu.embedded_shaders or not hasattr(gpu.lib, "fxInterpolateRGB"):
            self.skipTest("Requires embedded packed RGB")
        # A moving object can cross a pixel with the same background at A and B.
        h, w = 143, 517
        a = np.full((h, w, 3), 32, np.uint8)
        b = a.copy()
        stripe = np.random.default_rng(706).integers(80, 255, (80, 18, 3), dtype=np.uint8)
        a[30:110, 200:218] = stripe
        b[30:110, 224:242] = stripe
        for end in (a, b):
            left, right = gpu._inputs(a, end)
            for n in range(2, 7):
                with self.subTest(static=end is a, multiplier=n):
                    ref = gpu.interpolate_batch(a, end, n)
                    rgba = np.empty((n-1, h, w, 4), dtype=np.uint8)
                    self.assertEqual(gpu.lib.fxInterpolate(gpu.handle, w, h, left.ctypes.data,
                                     right.ctypes.data, n, rgba.ctypes.data, rgba.nbytes, None), 0)
                    np.testing.assert_array_equal(rgba[..., :3], ref)
                    self.assertTrue(np.all(rgba[..., 3] == 255))
                    if end is a:
                        self.assertTrue(np.all(ref == a))

    def test_packed_rgb_layout_and_precision_switches(self):
        if not hasattr(self.gpu.lib, "fxInterpolateRGB"):
            self.skipTest("Requires v0.6.4 packed output")
        rng = np.random.default_rng(604)
        a = rng.integers(0, 256, (363, 805, 3), dtype=np.uint8)
        b = np.roll(a, (9, -13), axis=(0, 1))
        with D3D11() as gpu:
            for mode, n in ((0, 3), (1, 4), (2, 2), (1, 3), (0, 4)):
                self.assertEqual(gpu.lib.fxSetLumaMode(gpu.handle, mode), 0)
                with D3D11(luma8=mode == 1, luma_mixed=mode == 2) as ref:
                    expected = ref.interpolate_batch(a, b, n)
                result = gpu.interpolate_batch(a, b, n)
                np.testing.assert_array_equal(result, expected)
                gpu.interpolate(a, b)  # switch to RGBA model output and back
                np.testing.assert_array_equal(gpu.interpolate_batch(a, b, n), expected)
                self.assertTrue(result.flags.owndata and result.flags.c_contiguous)

    def test_large_readback_alignment_and_guards(self):
        if not hasattr(self.gpu.lib, "fxInterpolateNextRGB"):
            self.skipTest("Requires v0.6.8")
        # Both layouts exceed 4 MiB per output and the row byte counts are
        # multiples of 16. Offset the second destination by one byte to
        # exercise the fallback without changing the shader or input frames.
        h, w = 1025, 1376
        rng = np.random.default_rng(608)
        a = rng.integers(0, 256, (h, w, 4), dtype=np.uint8)
        b = np.roll(a, 31, axis=1)
        with D3D11(luma8=True, half_flow=True) as gpu:
            for channels, fn in ((3, gpu.lib.fxInterpolateRGB), (4, gpu.lib.fxInterpolate)):
                length = 2*h*w*channels
                outputs = []
                for offset in (0, 1):
                    storage = np.full(length + 64, 0xa5, dtype=np.uint8)
                    start = 16 + (-storage.ctypes.data % 16) + offset
                    dst = storage[start:start+length]
                    self.assertEqual(fn(gpu.handle, w, h, a.ctypes.data, b.ctypes.data,
                                        3, dst.ctypes.data, length, None), 0)
                    self.assertTrue(np.all(storage[:start] == 0xa5))
                    self.assertTrue(np.all(storage[start+length:] == 0xa5))
                    outputs.append(dst)
                np.testing.assert_array_equal(*outputs)

    def test_sequence_reuses_last_endpoint(self):
        if not hasattr(self.gpu.lib, "fxInterpolateNextRGB"):
            self.skipTest("Requires v0.6.8")
        rng = np.random.default_rng(608)
        for half, fast in ((False, False), (True, True)):
            options = dict(half_flow=half, performance=fast, luma8=True)
            with D3D11(**options) as gpu, D3D11(**options) as reference:
                images = [rng.integers(0, 256, (255, 805, 3), dtype=np.uint8) for _ in range(5)]
                a, b, c, d, e = images
                with self.assertRaisesRegex(RuntimeError, "Seed"):
                    gpu.interpolate_next(c, 4)
                gpu.interpolate_batch(a, b, 4)
                # Changes to the caller's array cannot alter the uploaded B.
                saved = b.copy()
                b.fill(0)
                with self.assertRaises(ValueError):
                    gpu.interpolate_next(c, 7)
                with self.assertRaisesRegex(RuntimeError, "Seed"):
                    gpu.interpolate_next(c[:-1], 2)
                for left, right, n in [(saved, c, 5), (c, d, 6), (d, e, 2)]:
                    batch = gpu.interpolate_next(right, n)
                    self.assertTrue(batch.flags.owndata and batch.flags.c_contiguous)
                    np.testing.assert_array_equal(batch, reference.interpolate_batch(left, right, n))
                gpu.interpolate(a, c)
                with self.assertRaisesRegex(RuntimeError, "Seed"):
                    gpu.interpolate_next(d, 4)
                gpu.interpolate(c, a, flow_only=True)
                np.testing.assert_array_equal(gpu.interpolate_next(e, 4),
                                              reference.interpolate_batch(a, e, 4))
                gpu.samples(a, e, [1])
                with self.assertRaisesRegex(RuntimeError, "Seed"):
                    gpu.interpolate_next(a, 2)
                small = [np.ascontiguousarray(x[:39, :257]) for x in (a, c, e)]
                gpu.interpolate_batch(*small[:2], 3)
                np.testing.assert_array_equal(gpu.interpolate_next(small[2], 4),
                                              reference.interpolate_batch(*small[1:], 4))
            with self.assertRaisesRegex(RuntimeError, "closed"):
                gpu.interpolate_next(a, 4)

    def test_half_flow_geometry_and_switches(self):
        if not hasattr(self.gpu.lib, "fxSetHalfFlow"):
            self.skipTest("Requires v0.6.7")
        # The input displacement is 48 full-size pixels, including in odd
        # dimensions. Score all phases against the actual translated texture.
        y, x = np.ogrid[:455, :803]
        def pattern(offset):
            u = x + offset
            return np.stack((126 + 85*np.sin((u+y)/17), 120 + 60*np.cos((u-y)/31),
                             95 + 75*np.cos(u/11 + y/19)), axis=2).astype(np.uint8)

        a, b = pattern(0), pattern(48)
        roi = np.s_[64:-64, 96:-96]
        with D3D11(half_flow=True, luma8=True) as gpu:
            toggle = gpu.lib.fxSetHalfFlow
            self.assertNotEqual(toggle(None, 1), 0)
            self.assertNotEqual(toggle(gpu.handle, 2), 0)
            np.testing.assert_array_equal(gpu.interpolate(a, a, flow_only=True), a)
            mid = gpu.interpolate(a, b, flow_only=True)
            model = gpu.interpolate(a, b)
            for n in (2, 3, 4, 6):
                frames = gpu.interpolate_batch(a, b, n)
                self.assertEqual(frames.shape, (n-1, *a.shape))
                np.testing.assert_allclose(frames, gpu.interpolate_batch(b, a, n)[::-1], atol=1)
                if n % 2 == 0:
                    np.testing.assert_array_equal(frames[n//2-1], mid)
                for i, image in enumerate(frames, 1):
                    truth = pattern(48*i//n)[roi].astype(np.float32)
                    self.assertLess(np.abs(image[roi] - truth).mean(), 4.0)
            self.assertEqual(toggle(gpu.handle, 0), 0)
            np.testing.assert_array_equal(model, gpu.interpolate(a, b))
            normal = gpu.interpolate(a, b, flow_only=True)
            self.assertFalse(np.array_equal(mid, normal))
            small = [np.ascontiguousarray(im[:39]) for im in (a, b)]
            fallback = gpu.interpolate_batch(*small, 4)
            self.assertEqual(toggle(gpu.handle, 1), 0)
            np.testing.assert_array_equal(fallback, gpu.interpolate_batch(*small, 4))
            np.testing.assert_array_equal(mid, gpu.interpolate(a, b, flow_only=True))

    def test_wide_motion_horizontal_pan(self):
        if not hasattr(self.gpu.lib, "fxSetWideMotion"):
            self.skipTest("Requires v0.6.6")
        import cv2
        # At 1280x720 a 192-pixel pan spans six cells at the coarsest level.
        rng = np.random.default_rng(606)
        patch = rng.integers(0, 256, (34, 72, 3), dtype=np.uint8)
        scene = cv2.resize(patch, (1536, 720), interpolation=cv2.INTER_CUBIC)
        a, target, b = [np.ascontiguousarray(scene[:, x:x+1280]) for x in (0, 96, 192)]
        roi = np.s_[64:-64, 224:-224]
        for fast in (False, True):
            with D3D11(wide_motion=True, performance=fast, luma8=True) as gpu:
                toggle = gpu.lib.fxSetWideMotion
                self.assertNotEqual(toggle(None, 1), 0)
                self.assertNotEqual(toggle(gpu.handle, -1), 0)
                mid = gpu.interpolate(a, b, flow_only=True)
                model = gpu.interpolate(a, b)
                for n in (3, 4):
                    batch = gpu.interpolate_batch(a, b, n)
                    np.testing.assert_allclose(batch, gpu.interpolate_batch(b, a, n)[::-1], atol=1)
                    if n == 4:
                        np.testing.assert_array_equal(batch[1], mid)
                    for i, frame in enumerate(batch, 1):
                        pos = i * 192 // n
                        truth = scene[:, pos:pos+1280]
                        self.assertLess(cv2.norm(frame[roi], truth[roi], cv2.NORM_L1),
                                        0.25 * cv2.norm(a[roi], truth[roi], cv2.NORM_L1))
                self.assertEqual(toggle(gpu.handle, 0), 0)
                local = gpu.interpolate(a, b, flow_only=True)
                self.assertLess(cv2.norm(mid[roi], target[roi], cv2.NORM_L1),
                                0.25 * cv2.norm(local[roi], target[roi], cv2.NORM_L1))
                np.testing.assert_array_equal(model, gpu.interpolate(a, b))
                self.assertEqual(toggle(gpu.handle, 1), 0)
                np.testing.assert_array_equal(mid, gpu.interpolate(a, b, flow_only=True))

    def test_pixel_art_translation_and_rejection(self):
        if not hasattr(self.gpu.lib, "fxSetPixelArt"):
            self.skipTest("Requires v0.6.5")
        # A two-colour hollow sprite moves across both axes of a tile corner.
        def frame(x, y):
            image = np.full((263, 385, 3), (31, 73, 202), np.uint8)
            image[y:y+21, x:x+18] = (242, 179, 51)
            image[y+4:y+15, x+6:x+12] = (31, 73, 202)
            image[y+1:y+8, x+2:x+5] = (191, 46, 87)
            return image

        a, b = frame(101, 99), frame(137, 123)
        for fast in (False, True):
            with D3D11(pixel_art=True, performance=fast, luma8=True) as gpu:
                toggle = gpu.lib.fxSetPixelArt
                self.assertNotEqual(toggle(None, 1), 0)
                self.assertNotEqual(toggle(gpu.handle, 2), 0)
                for n in range(2, 7):
                    batch = gpu.interpolate_batch(a, b, n)
                    for i, im in enumerate(batch, 1):
                        target = frame(101 + round(36*i/n), 99 + round(24*i/n))
                        np.testing.assert_array_equal(im[99:144, 101:155], target[99:144, 101:155])
                    np.testing.assert_allclose(batch, gpu.interpolate_batch(b, a, n)[::-1], atol=1)
                    if n % 2 == 0:
                        np.testing.assert_array_equal(batch[n//2-1], gpu.interpolate(a, b, flow_only=True))
                changed = b.copy()
                changed[127, 140] = (7, 83, 123)
                occluded = b.copy()
                occluded[131:136, 137:155] = (31, 73, 202)
                clipped = frame(0, 99)
                cases = [(a, changed), (a, occluded), (clipped, frame(36, 123))]
                rejected = [gpu.interpolate_batch(x, y, 4) for x, y in cases]
                model = gpu.interpolate(a, b)
                self.assertEqual(toggle(gpu.handle, 0), 0)
                for result, (x, y) in zip(rejected, cases):
                    np.testing.assert_array_equal(result, gpu.interpolate_batch(x, y, 4))
                np.testing.assert_array_equal(model, gpu.interpolate(a, b))
                self.assertFalse(np.array_equal(batch, gpu.interpolate_batch(a, b, n)))

    def test_batch(self):
        a, _, b = synthetic(39)
        a, b = (np.tile(frame, (2, 2, 1))[:-1, :-1] for frame in (a, b))
        a[141, 240:260] = b[141, 240:260] = 255
        for invalid in (1, 7, -1, True, 3.0, "4"):
            with self.assertRaises(ValueError):
                self.gpu.interpolate_batch(a, b, invalid)
        with D3D11(luma8=True) as gpu:
            reference = gpu.interpolate(a, b, flow_only=True)
            for n in range(2, 7):
                result = gpu.interpolate_batch(a, b, n)
                self.assertEqual(result.shape, (n-1, *a.shape))
                self.assertEqual(result.dtype, np.uint8)
                self.assertTrue(result.flags.c_contiguous and result.flags.owndata)
                self.assertTrue(np.all(result[:, 141, 240:260] == 255))
                if n % 2 == 0:
                    np.testing.assert_array_equal(result[n//2-1], reference)
                np.testing.assert_allclose(result, gpu.interpolate_batch(b, a, n)[::-1], atol=1)
                for frame in gpu.interpolate_batch(a, a, n):
                    np.testing.assert_array_equal(frame, a)
        with self.assertRaises(RuntimeError):
            gpu.interpolate_batch(a, b, 3)

    def test_batch_timestamps(self):
        # A horizontal pan by 10 or 12 pixels gives exact integer positions at
        # every supported timestamp. Ignore the newly exposed border.
        rng = np.random.default_rng(611)
        a = rng.integers(0, 256, (192, 320, 3), dtype=np.uint8)
        for n in range(3, 7):
            distance = 10 if n == 5 else 12
            b = np.roll(a, distance, axis=1)
            for i, frame in enumerate(self.gpu.interpolate_batch(a, b, n), 1):
                target = np.roll(a, distance * i // n, axis=1)
                error = np.abs(frame.astype(float) - target)[32:-32, 32:-32]
                self.assertLess(error.mean(), 8)

    def test_performance_search_and_hud(self):
        with self.assertRaises(ValueError):
            D3D11(performance=True, shader="ignored.hlsl")
        a, _, b = synthetic(7)
        with D3D11(performance=True) as fast:
            np.testing.assert_array_equal(fast.interpolate(a, b), self.gpu.interpolate(a, b))
            left, right = (np.tile(frame, (2, 2, 1)) for frame in (a, b))
            left[140, 240:260] = right[140, 240:260] = 255
            for pure in (False, True):
                result = fast.interpolate(left, right, flow_only=pure)
                self.assertTrue(np.all(result[140, 240:260] == 255))
                self.assertTrue(np.any(result != self.gpu.interpolate(left, right, flow_only=pure)))
                np.testing.assert_allclose(result, fast.interpolate(right, left, flow_only=pure), atol=1)
                np.testing.assert_array_equal(fast.interpolate(left, left, flow_only=pure), left)

    def test_luma8_interpolation(self):
        a, _, b = synthetic(39)
        a, b = (np.tile(frame, (2, 2, 1))[:-1, :-1] for frame in (a, b))
        a[141, 240:260] = b[141, 240:260] = 255
        for fast in (False, True):
            with D3D11(performance=fast, luma8=True) as gpu:
                for pure in (False, True):
                    mid = gpu.interpolate(a, b, flow_only=pure)
                    np.testing.assert_array_equal(mid[141, 240:260], a[141, 240:260])
                    np.testing.assert_allclose(mid, gpu.interpolate(b, a, flow_only=pure), atol=1)
                    np.testing.assert_array_equal(gpu.interpolate(a, a, flow_only=pure), a)
                if not fast:
                    with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "inference-only"):
                        train(tmp, tmp, 1, 42, False, gpu)

    def test_luma8_native_switch(self):
        a, _, b = synthetic(39)
        with D3D11() as gpu:
            toggle = gpu.lib.fxSetLuma8
            self.assertNotEqual(toggle(None, 1), 0)
            original = gpu.interpolate(a, b, flow_only=True)
            self.assertEqual(toggle(gpu.handle, 1), 0)
            compact = gpu.interpolate(a, b, flow_only=True)
            self.assertTrue(np.any(compact != original))
            self.assertNotEqual(toggle(gpu.handle, 2), 0)
            np.testing.assert_array_equal(gpu.interpolate(a, b, flow_only=True), compact)
            self.assertEqual(toggle(gpu.handle, 0), 0)
            np.testing.assert_array_equal(gpu.interpolate(a, b, flow_only=True), original)

    def test_mixed_luminance_boundary_and_switch(self):
        with self.assertRaisesRegex(ValueError, "either"):
            D3D11(luma8=True, luma_mixed=True)
        a, _, b = synthetic(40)
        with D3D11(luma_mixed=True) as gpu:
            with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "inference-only"):
                train(tmp, tmp, 1, 42, False, gpu)
            mode = gpu.lib.fxSetLumaMode
            for scale in (1, 3):
                left, right = (np.tile(frame, (scale, scale, 1))[:-1, :-1] for frame in (a, b))
                mixed = gpu.interpolate(left, right, flow_only=True)
                np.testing.assert_allclose(gpu.interpolate(right, left, flow_only=True), mixed, atol=1)
                np.testing.assert_array_equal(gpu.interpolate(left, left, flow_only=True), left)
                self.assertNotEqual(mode(gpu.handle, 3), 0)
                np.testing.assert_array_equal(gpu.interpolate(left, right, flow_only=True), mixed)
                self.assertEqual(gpu.lib.fxSetLuma8(gpu.handle, 1), 0)
                compact = gpu.interpolate(left, right, flow_only=True)
                # Only the larger pyramid has a fifth level.
                self.assertEqual(np.array_equal(compact, mixed), scale == 1)
                self.assertEqual(mode(gpu.handle, 2), 0)
                np.testing.assert_array_equal(gpu.interpolate(left, right, flow_only=True), mixed)

    def _flow_samples(self, a, b):
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        indices = np.arange(a.shape[0] * a.shape[1])
        with tempfile.TemporaryDirectory() as tmp:
            shader = Path(tmp) / "blend.hlsl"
            shader.write_text("#define FX_PROBE_BLEND 1\n" + source, encoding="utf8")
            with D3D11(shader=shader) as probe:
                return probe.samples(a, b, indices)

    def test_flow_blend_matches_cpu(self):
        a, _, b = synthetic(37)
        features, colors = self._flow_samples(a, b)
        left, right, raw = colors.transpose(1, 0, 2)
        ea, eb = features[:, 0, 4:6].T
        bias = .175 * (np.clip(4 * (eb - ea), -1, 1) + (eb - ea) / (ea + eb + .04))
        warped = (left + right) * .5 + bias[:, None] * (left - right)
        separation = np.linalg.norm(features[:, :, 6:8].sum(axis=1), axis=1)
        error = features[:, :, 2].max(axis=1)
        miss = np.maximum(error, separation * .25)
        self.assertTrue(np.any((miss > error) & (error < 1) & (np.minimum(ea, eb) > 0)))
        residual = np.minimum(ea, eb)
        limit = .1 + .4 * np.clip(.5 * miss + 2 * residual - .25, 0, 1)
        fallback = limit * np.minimum(1, 4 * residual) * np.minimum(1, miss)
        self.assertTrue(np.any((limit < .4) & (fallback > 0)))
        self.assertTrue(np.any(fallback > .4))
        expected = warped + fallback[:, None] * (raw - warped)
        actual = self.gpu.interpolate(a, b, flow_only=True)
        np.testing.assert_allclose(actual.reshape(-1, 3), expected * 255, atol=1)

    def test_flow_blend_is_bounded_and_independent_of_model(self):
        a, _, b = synthetic(37)
        _, colors = self._flow_samples(a, b)
        left, right, raw = (colors[:, i] * 255 for i in range(3))
        flow = self.gpu.interpolate(a, b, flow_only=True)
        # Each warp keeps at least 15% before the optional raw fallback.
        # The four extreme blends bound every channel, including at the border.
        mean = (left + right) * 0.5
        span = 0.35 * np.abs(left - right)
        low, high = mean - span, mean + span
        # The input mean can contribute at most 50% when trajectories conflict.
        limit = 0.5
        low = np.minimum(low, (1 - limit) * low + limit * raw)
        high = np.maximum(high, (1 - limit) * high + limit * raw)
        actual = flow.reshape(-1, 3).astype(np.float32)
        self.assertTrue(np.all((actual >= low - 1) & (actual <= high + 1)))
        self.assertTrue(np.any(np.abs(actual - mean) > 2))
        model = load_model(GPU_MODEL)
        model["bias"][:] = -100
        self.gpu.interpolate(a, b, model)
        np.testing.assert_array_equal(self.gpu.interpolate(a, b, flow_only=True), flow)
        np.testing.assert_allclose(self.gpu.interpolate(b, a, flow_only=True), flow, atol=1)

    def test_reuse_probe_preserves_static_and_primary_motion(self):
        code = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        a, _, b = synthetic(7)
        # Use a full pyramid with a non-coarsest level in (100, 200].
        a, b = (np.tile(frame, (3, 3, 1)) for frame in (a, b))
        idx = np.arange(0, a.shape[0] * a.shape[1], 53)
        with tempfile.TemporaryDirectory() as tmp:
            shader = Path(tmp) / "probe.hlsl"
            shader.write_text("#define FX_PROBE_FLOW 1\n" + code, encoding="utf8")
            with D3D11(shader=shader) as normal:
                base = normal.samples(a, b, idx)[0][:, 0]
            shader.write_text("#define FX_PROBE_FLOW 1\n#define FX_PROBE_DUAL 1\n"
                              "#define FX_PROBE_REUSE 200\n" + code, encoding="utf8")
            with D3D11(shader=shader) as reuse:
                pair = reuse.samples(a, b, idx)[0][:, 0]
                np.testing.assert_array_equal(pair[:, [0, 1, 4, 5]], base[:, [0, 1, 4, 5]])
                self.assertTrue(np.any(pair[:, 4:6] != pair[:, 6:8]))
                self.assertTrue(np.all(reuse.samples(a, a, idx)[0][:, 0] == 0))

    def test_sample_inference_parity(self):
        model = load_model(GPU_MODEL)
        a, _, b = synthetic(7)
        for width, height in [(253, 141), (32, 32), (256, 144)]:
            left, right = a[:height, :width], b[:height, :width]
            result = self.gpu.interpolate(left, right)
            indices = np.arange(width * height)
            features, colors = self.gpu.samples(left, right, indices)
            expected = predict(features, colors, model)[0].reshape(result.shape)
            np.testing.assert_allclose(result, expected * 255, atol=1)
            reverse = self.gpu.interpolate(right, left, model)
            np.testing.assert_allclose(result, reverse, atol=1)
            np.testing.assert_array_equal(self.gpu.interpolate(left, left), left)
            flow = self.gpu.interpolate(left, right, flow_only=True)
            self.assertFalse(np.array_equal(result, flow))
            with self.assertRaises(ValueError):
                self.gpu.samples(left, right, [width * height])

    def test_shared_scores_with_custom_weights(self):
        a, _, b = synthetic(13)
        a, b = a[:135, :239].copy(), b[:135, :239].copy()
        # Include masked HUD pixels and flat regions alongside motion.
        a[2:12, 2:12] = b[2:12, 2:12] = 255
        a[40:90, 50:100] = b[40:90, 50:100] = (19, 70, 128)
        indices = np.arange(a.shape[0] * a.shape[1])
        features, colors = self.gpu.samples(a, b, indices)
        np.testing.assert_array_equal(features[:, 0, 5:7], features[:, 1, 5:7])
        self.assertTrue(np.any(features[:, :, 7] > 0))
        model = load_model(GPU_MODEL)
        # Exercise both shared colour terms and the unused mask weights.
        model["w"][5:7] *= -2
        model["w"][7] = 100
        expected = predict(features, colors, model)[0].reshape(a.shape)
        actual = self.gpu.interpolate(a, b, model)
        np.testing.assert_allclose(actual, expected * 255, atol=1)
        model["w"][7] = -100
        np.testing.assert_array_equal(self.gpu.interpolate(a, b, model), actual)
        np.testing.assert_array_equal(actual[4:10, 4:10], a[4:10, 4:10])

    def test_fine_grid_and_model_override(self):
        a, _, b = motion_triplet(200)
        # Odd dimensions and a nontrivial pyramid exercise the fine-grid shader.
        a, b = a[:-1, :-1], b[:-1, :-1]
        result = self.gpu.interpolate(a, b)
        old = self.gpu.interpolate(a, b, load_model())
        self.assertFalse(np.array_equal(result, old))
        indices = np.arange(0, a.shape[0] * a.shape[1], 11)
        features, colors = self.gpu.samples(a, b, indices)
        expected = predict(features, colors, load_model(GPU_MODEL))[0]
        np.testing.assert_allclose(result.reshape(-1, 3)[indices], expected * 255, atol=1)
        np.testing.assert_allclose(result, self.gpu.interpolate(b, a), atol=1)

    def test_stationary_region_beside_motion(self):
        # Cross the 400-pixel threshold and leave a partial block at the edge.
        rng = np.random.default_rng(17)
        for width in (400, 401, 853):
            a = rng.integers(0, 220, (225, width, 3), dtype=np.uint8)
            b = a.copy()
            b[:, width//2:] = np.roll(b[:, width//2:], (5, 17), axis=(0, 1))
            static = np.s_[:, :width//2-12]
            for pure in (True, False):
                with self.subTest(width=width, pure=pure):
                    mid = self.gpu.interpolate(a, b, flow_only=pure)
                    np.testing.assert_array_equal(mid[static], a[static])
                    np.testing.assert_array_equal(self.gpu.interpolate(a, a, flow_only=pure), a)
                    np.testing.assert_allclose(self.gpu.interpolate(b, a, flow_only=pure), mid, atol=1)

    def test_moving_posts(self):
        # Render three instants independently. A foreground post occludes a
        # different part of the same textured background at each instant.
        y, x = np.indices((144, 256))
        wall = np.stack((25 + (x*3 + y//5) % 112, 64 + (x//10 + y//12) % 2 * 80,
                         60 + (x*2 + y) % 90), axis=2).astype(np.uint8)
        for color in [(16, 13, 10), (252, 249, 246)]:
            for shift in (4, 6):
                with self.subTest(color=color, shift=shift):
                    frames = []
                    for step in (-1, 0, 1):
                        frame = wall.copy()
                        frame[(x - step * shift) % 50 < 12] = color
                        frames.append(frame)
                    a, target, b = frames
                    mid = self.gpu.interpolate(a, b)
                    np.testing.assert_allclose(self.gpu.interpolate(b, a), mid, atol=1)
                    blend = np.rint((a.astype(np.float32) + b) * .5).astype(np.uint8)
                    self.assertLess(edge_error(target, mid)[0], edge_error(target, blend)[0])

    def test_fast_translation_with_fine_grid(self):
        # Known 64-pixel motion, with independently evaluated middle frame.
        y, x = np.indices((361, 641))
        frames = []
        for t in (-1, 0, 1):
            u = x - t * 32
            frames.append(np.stack((125 + 90 * np.sin(u / 15),
                                    90 + 65 * np.cos((u + y) / 31),
                                    60 + (u // 11 + y // 17) % 4 * 44),
                                   axis=2).astype(np.uint8))
        a, target, b = frames
        roi = np.s_[48:-48, 96:-96]
        truth = target[roi].astype(np.float32)
        mean = (a[roi].astype(np.float32) + b[roi]) * 0.5
        for pure in (True, False):
            with self.subTest(pure=pure):
                mid = self.gpu.interpolate(a, b, flow_only=pure)
                self.assertLess(np.abs(mid[roi] - truth).mean(),
                                0.5 * np.abs(mean - truth).mean())
                np.testing.assert_allclose(self.gpu.interpolate(b, a, flow_only=pure),
                                           mid, atol=1)

    @staticmethod
    def _translated_lines(width, shift, color):
        # The texture travels with the line, making the translation observable.
        y, x = np.indices((361, 641))
        roi = (y > 30) & (y < 331) & (x > 64) & (x < 577)
        frames, strokes = [], []
        for t in (-1, 0, 1):
            u, v = x - t * shift, y + t * (shift // 3)
            image = np.stack((110 + 50 * np.sin(u / 13),
                              105 + 45 * np.cos((u + v) / 17),
                              65 + (u // 11 + v // 17) % 4 * 30), axis=2).astype(np.uint8)
            line = (u + v // 9) % 47 < width
            image[line] = color
            strokes.append(line & roi)
            frames.append(image)
        return frames, strokes

    def test_coarse_alternative_is_flow_only(self):
        (a, _, b), _ = self._translated_lines(2, 19, 20)
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        indices = np.arange(0, a.shape[0] * a.shape[1], 17)
        with tempfile.TemporaryDirectory() as tmp:
            shader = Path(tmp) / "single.hlsl"
            shader.write_text("#undef FX_FLOW_COARSE\n" + source, encoding="utf8")
            with D3D11(luma8=True) as gpu, D3D11(luma8=True, shader=shader) as single:
                self.assertFalse(np.array_equal(gpu.interpolate(a, b, flow_only=True),
                                                single.interpolate(a, b, flow_only=True)))
                # In a 0..7 scene even the maximum 25-tap raw SAD is below
                # one. Switching to an unrelated motion here amplifies noise.
                dark = (a >> 5, b >> 5)
                np.testing.assert_array_equal(gpu.interpolate(*dark, flow_only=True),
                                              single.interpolate(*dark, flow_only=True))
                np.testing.assert_array_equal(gpu.interpolate(a, b), single.interpolate(a, b))
                for actual, expected in zip(gpu.samples(a, b, indices), single.samples(a, b, indices)):
                    np.testing.assert_array_equal(actual, expected)

    def test_translated_thin_lines_and_old_positions(self):
        # Score the true line and its two displaced copies independently.
        with D3D11(luma8=True) as gpu:
            # A 38 px displacement aliases on the 47 px pattern. Require
            # recovery at the midpoint and suppression of both old copies.
            cases = [(1, 7, 225, .15, .10), (2, 19, 20, .15, .15), (3, 32, 225, .05, .05)]
            for width, shift, color, line_limit, ghost_limit in cases:
                (a, target, b), strokes = self._translated_lines(width, shift, color)
                result = gpu.interpolate(a, b, flow_only=True)
                error = np.abs(result.astype(np.float32) - target)
                blend = np.abs((a.astype(np.float32) + b) * .5 - target)
                ghosts = (strokes[0] | strokes[2]) & ~strokes[1]
                with self.subTest(width=width, shift=shift):
                    self.assertLess(error[strokes[1]].mean(), line_limit * blend[strokes[1]].mean())
                    self.assertLess(error[ghosts].mean(), ghost_limit * blend[ghosts].mean())

    def _check_crossing(self, shift, max_ratio):
        # Measure only the foreground. Large background areas can hide a
        # broken silhouette in a whole-frame average.
        y, x = np.indices((540, 960))
        frames = []
        for t in (-1, 0, 1):
            image = np.stack((42 + ((x + 4*t)//43 % 3)*22, 76 + y//20,
                              110 + ((x + 4*t + y)//27 % 2)*40), axis=2).astype(np.uint8)
            u, v = x - 480 - t*shift, y - 270 + t*16
            body = (abs(u) < 76) & (abs(v) < 34)
            image[body] = (234, 106, 20)
            image[body & (v < 0) & (abs(u) < 64)] = (235, 233, 216)
            image[body & (abs(u) % 23 < 9) & (v < 25) & (v > -21)] = (30, 40, 40)
            if t == 0:
                mask = body
            frames.append(image)
        a, target, b = frames
        truth = target[mask].astype(np.float32)
        blend = (a[mask].astype(np.float32) + b[mask]) * 0.5
        for pure in (False, True):
            with self.subTest(pure=pure):
                mid = self.gpu.interpolate(a, b, flow_only=pure)
                self.assertLess(np.abs(mid[mask] - truth).mean(),
                                max_ratio * np.abs(blend - truth).mean())
                np.testing.assert_allclose(mid, self.gpu.interpolate(b, a, flow_only=pure),
                                           atol=1)

    def test_crossing_foreground_on_slow_background(self):
        self._check_crossing(32, 0.5)

    def test_crossing_between_coarse_grid_positions(self):
        # A 56-pixel displacement falls between coarse motion candidates.
        # Check the off-grid case separately from the easier 64-pixel one.
        self._check_crossing(28, 0.7)

    def test_opposing_motion_at_silhouette(self):
        # The background slides left while the foreground moves down-right.
        # Odd dimensions exercise the 13-tap intermediate and 9-tap final pass.
        y, x = np.indices((481, 853))
        for shift in (14, 32):
            frames = []
            for t in (-1, 0, 1):
                z = x + 16*t
                frame = np.stack((36 + z//24 % 2 * 63, 60 + (z//47 + y//41) % 2 * 36,
                                  72 + (z*3 + y//9) % 95), axis=2).astype(np.uint8)
                u, v = x - 426 - shift*t, y - 240 - (shift//2)*t
                body = (abs(u) < 114) & (abs(v) < 58)
                frame[body] = (229, 49, 30)
                frame[body & (abs(u) < 91) & (v < 0) & (v > -46)] = (19, 43, 58)
                frame[body & (abs(u) % 32 < 8) & (v > 18) & (v < 34)] = (253, 202, 108)
                frames.append(frame)
            a, target, b = frames
            # Score only the object and its immediate surroundings.
            roi = np.s_[156:324, 290:562]
            truth = target[roi].astype(np.float32)
            blend = (a[roi].astype(np.float32) + b[roi]) * 0.5
            for pure in (True, False):
                with self.subTest(shift=shift, pure=pure):
                    mid = self.gpu.interpolate(a, b, flow_only=pure)
                    self.assertLess(np.abs(mid[roi] - truth).mean(),
                                    0.40 * np.abs(blend - truth).mean())
                    reverse = self.gpu.interpolate(b, a, flow_only=pure)
                    np.testing.assert_allclose(reverse, mid, atol=1)

    def test_approaching_tiled_surface(self):
        # Project a repeated pattern at five instants. Incorrect tile matches
        # can switch between successive generated frames during a camera move.
        y, x = np.indices((481, 961), dtype=np.float32)
        frames = []
        for step in range(-2, 3):
            scale = 1 + 0.04 * step
            u, v = (x - 480) / scale, (y - 240) / scale
            tiles = (u//18 + v//16) % 2
            frames.append(np.stack((35 + tiles*160, 100 + 70*np.sin(u/53),
                                    110 + 55*np.cos(v/43)), axis=2).astype(np.uint8))

        roi = np.s_[24:-24, 24:-24]
        for pure in (False, True):
            with self.subTest(pure=pure):
                errors, blends = [], []
                for i in (0, 2):
                    a, target, b = frames[i:i+3]
                    mid = self.gpu.interpolate(a, b, flow_only=pure)
                    truth = target[roi].astype(np.float32)
                    errors.append(mid[roi] - truth)
                    blends.append((a[roi].astype(np.float32) + b[roi]) * 0.5 - truth)
                self.assertLess(np.abs(errors).mean(), 0.25 * np.abs(blends).mean())
                self.assertLess(np.abs(errors[1] - errors[0]).mean(),
                                0.35 * np.abs(blends[1] - blends[0]).mean())

    def test_rotating_view_with_crossing_foreground(self):
        # Render all three instants analytically. The half-resolution layer
        # has a long edge above 400 and the foreground hides part of a turn.
        y, x = np.indices((481, 961), dtype=np.float32)
        x -= 480
        y -= 240
        frames = []
        for t in (-1, 0, 1):
            angle = 0.055 * t
            u = x * np.cos(angle) - y * np.sin(angle)
            v = y * np.cos(angle) + x * np.sin(angle)
            wall = np.stack((100 + 61*np.sin(u/9), 90 + 50*np.cos(v/13),
                             125 + 75*np.sin((u+v)/21)), axis=2).astype(np.uint8)
            wall[(abs(x - 210 - 21*t) < 32) & (abs(y) < 120)] = (240, 170, 27)
            frames.append(wall)
        a, target, b = frames
        region = np.s_[60:-60, 60:-60]
        truth = target[region].astype(np.float32)
        blend = (a[region].astype(np.float32) + b[region]) * 0.5
        for pure in (True, False):
            with self.subTest(pure=pure):
                mid = self.gpu.interpolate(a, b, flow_only=pure)
                self.assertLess(np.abs(mid[region] - truth).mean(),
                                np.abs(blend - truth).mean())
                np.testing.assert_allclose(self.gpu.interpolate(b, a, flow_only=pure),
                                           mid, atol=1)

    def test_stationary_crosshair(self):
        rng = np.random.default_rng(42)
        a = rng.integers(0, 210, (144, 256, 3), dtype=np.uint8)
        b = np.roll(a, 16, axis=1)
        strokes = np.zeros(a.shape[:2], dtype=bool)
        strokes[72, 118:139] = True
        strokes[62:83, 128] = True
        strokes[:9, 0] = True
        strokes[-1, -10:] = True
        a[strokes] = b[strokes] = 255
        result = self.gpu.interpolate(a, b)
        np.testing.assert_array_equal(result[strokes], a[strokes])
        flow = self.gpu.interpolate(a, b, flow_only=True)
        np.testing.assert_array_equal(flow[strokes], a[strokes])
        features, _ = self.gpu.samples(a, b, np.flatnonzero(strokes))
        self.assertTrue(np.all(features[..., 7] > 0))

    def test_colored_reticle_on_pan(self):
        rng = np.random.default_rng(42)
        a = rng.integers(0, 160, (144, 256, 3), dtype=np.uint8)
        b = np.roll(a, 16, axis=1)
        strokes = np.zeros(a.shape[:2], dtype=bool)
        strokes[72, 121:136] = True
        strokes[65:80, 128] = True
        strokes[70:75, 126:131] = False
        for color in ((0, 255, 0), (255, 0, 0), (0, 255, 255)):
            a[strokes] = b[strokes] = color
            for n in range(2, 7):
                for image in self.gpu.interpolate_batch(a, b, n):
                    np.testing.assert_array_equal(image[strokes], a[strokes])

    def test_train_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_dataset(root / "data", 5, 62)
            data, run = root / "data/train", root / "run"
            train(data, run, 1, 42, False, self.gpu)
            with self.assertRaisesRegex(ValueError, "original training backend"):
                train(data, run, 2, 42, True)
            path = run / "checkpoint.npz"
            original = path.read_bytes()
            with np.load(path, allow_pickle=False) as saved:
                arrays = dict(saved)
            meta = json.loads(arrays["metadata"].item())
            self.assertEqual(meta["backend"], "d3d11-block-v5-ring24px")
            for legacy in ("d3d11-block-v4", "d3d11-block-v5-grid9", "d3d11-block-v5-cross",
                           "d3d11-block-v5-neighbors", "d3d11-block-v5-trajectory",
                           "d3d11-block-v5-adaptive", "d3d11-block-v5-reach",
                           "d3d11-block-v5-footprint", "d3d11-block-v5-foreground",
                           "d3d11-block-v5-axial", "d3d11-block-v5-axial4",
                           "d3d11-block-v5-wide7", "d3d11-block-v5-ring12"):
                meta["backend"] = legacy
                arrays["metadata"] = json.dumps(meta)
                np.savez(path, **arrays)
                with self.assertRaisesRegex(ValueError, "original training backend"):
                    train(data, run, 2, 42, True, self.gpu)
            path.write_bytes(original)
            train(data, run, 2, 42, True, self.gpu)
            train(data, root / "full", 2, 42, False, self.gpu)
            resumed = load_model(run / "model.json")
            full = load_model(root / "full/model.json")
            for key in full:
                np.testing.assert_allclose(resumed[key], full[key], atol=1e-6)
            a, _, b = synthetic(211)
            result = self.gpu.interpolate(a, b, resumed)
            self.assertFalse(np.array_equal(result, self.gpu.interpolate(a, b)))
