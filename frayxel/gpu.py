"""Windows D3D11 inference and sparse training feature extraction."""

import ctypes as ct
import os
from pathlib import Path

import cv2
import numpy as np

from .core import validate
from .model import GPU_MODEL, SHAPES, load_model


class Timing(ct.Structure):
    _fields_ = [("flow_ms", ct.c_double), ("fusion_ms", ct.c_double)]


def load_library():
    if os.name != "nt" or ct.sizeof(ct.c_void_p) != 8:
        raise OSError("The D3D11 backend requires 64-bit Windows")
    root = Path(__file__).resolve().parent.parent
    default = root / "build" / "Release" / "frayxel_gpu.dll"
    path = Path(os.environ.get("FRAYXEL_DLL", default)).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Build frayxel_gpu first or set FRAYXEL_DLL. Missing {path}")
    lib = ct.CDLL(str(path))
    ptr = ct.c_void_p
    lib.fxCreate.argtypes = [ct.c_wchar_p, ct.c_int]
    lib.fxCreate.restype = ptr
    lib.fxAdapter.argtypes = [ptr]
    lib.fxAdapter.restype = ct.c_wchar_p
    lib.fxLastError.argtypes = []
    lib.fxLastError.restype = ct.c_char_p
    lib.fxDestroy.argtypes = [ptr]
    lib.fxDestroy.restype = None
    if hasattr(lib, "fxUsesEmbeddedShaders"):
        lib.fxUsesEmbeddedShaders.argtypes = [ptr]
        lib.fxUsesEmbeddedShaders.restype = ct.c_int
    if hasattr(lib, "fxSetHalfFlow"):
        lib.fxSetHalfFlow.argtypes = [ptr, ct.c_int]
        lib.fxSetHalfFlow.restype = ct.c_int
    if hasattr(lib, "fxSetWideMotion"):
        lib.fxSetWideMotion.argtypes = [ptr, ct.c_int]
        lib.fxSetWideMotion.restype = ct.c_int
    if hasattr(lib, "fxSetPixelArt"):
        lib.fxSetPixelArt.argtypes = [ptr, ct.c_int]
        lib.fxSetPixelArt.restype = ct.c_int
    if hasattr(lib, "fxSetLuma8"):
        lib.fxSetLuma8.argtypes = [ptr, ct.c_int]
        lib.fxSetLuma8.restype = ct.c_int
    if hasattr(lib, "fxSetLumaMode"):
        lib.fxSetLumaMode.argtypes = [ptr, ct.c_int]
        lib.fxSetLumaMode.restype = ct.c_int
    pair = [ptr, ct.c_uint, ct.c_uint, ptr, ptr]
    lib.fxMidpoint.argtypes = pair + [ptr, ptr, ct.POINTER(Timing)]
    lib.fxMidpoint.restype = ct.c_int
    if hasattr(lib, "fxInterpolate"):
        lib.fxInterpolate.argtypes = pair + [ct.c_uint, ptr, ct.c_size_t, ct.POINTER(Timing)]
        lib.fxInterpolate.restype = ct.c_int
        if hasattr(lib, "fxInterpolateRGB"):
            lib.fxInterpolateRGB.argtypes = lib.fxInterpolate.argtypes
            lib.fxInterpolateRGB.restype = ct.c_int
    if hasattr(lib, "fxInterpolateNextRGB"):
        for advance in (lib.fxInterpolateNext, lib.fxInterpolateNextRGB):
            advance.argtypes = [ptr, ct.c_uint, ct.c_uint, ptr, ct.c_uint, ptr,
                                ct.c_size_t, ct.POINTER(Timing)]
            advance.restype = ct.c_int
    lib.fxSamples.argtypes = pair + [ptr, ct.c_uint, ptr]
    lib.fxSamples.restype = ct.c_int
    return lib


class D3D11:
    """Reuse one instance per worker, on a single thread."""

    def __init__(self, adapter=-1, *, shader=None, performance=False, luma8=False, luma_mixed=False,
                 pixel_art=False, wide_motion=False, half_flow=False):
        if luma8 and luma_mixed:
            raise ValueError("Choose either 8-bit or mixed luminance")
        if performance and shader is not None:
            raise ValueError("Choose either performance mode or a custom shader")
        self.lib = load_library()
        if luma8 and not hasattr(self.lib, "fxSetLuma8"):
            raise RuntimeError("Rebuild frayxel_gpu for --luma8")
        if luma_mixed and not hasattr(self.lib, "fxSetLumaMode"):
            raise RuntimeError("Rebuild frayxel_gpu for --luma-mixed")
        if pixel_art and not hasattr(self.lib, "fxSetPixelArt"):
            raise RuntimeError("Rebuild frayxel_gpu for --pixel-art")
        if wide_motion and not hasattr(self.lib, "fxSetWideMotion"):
            raise RuntimeError("Rebuild frayxel_gpu for --wide-motion")
        if half_flow and not hasattr(self.lib, "fxSetHalfFlow"):
            raise RuntimeError("Rebuild frayxel_gpu for --half-flow")
        self.half_flow = half_flow
        self.wide_motion = wide_motion
        self.pixel_art = pixel_art
        self.luma8 = luma8
        self.luma_mixed = luma_mixed
        self.custom_shader = shader is not None or performance
        embedded = hasattr(self.lib, "fxUsesEmbeddedShaders")
        if shader is not None:
            source = str(Path(shader).resolve())
        else:
            path = (Path(self.lib._name).with_name("midpoint-performance.hlsl") if performance
                    else Path(__file__).with_name("midpoint.hlsl"))
            if embedded and not path.exists():
                source = ":frayxel-performance" if performance else ":frayxel-standard"
            else:
                if performance and not path.is_file():
                    raise FileNotFoundError("Rebuild frayxel_assets for performance mode")
                source = str(path.resolve())
        self.handle = self.lib.fxCreate(source, adapter)
        if not self.handle:
            self._fail()
        if ((half_flow and self.lib.fxSetHalfFlow(self.handle, 1)) or
                (wide_motion and self.lib.fxSetWideMotion(self.handle, 1)) or
                (pixel_art and self.lib.fxSetPixelArt(self.handle, 1)) or
                (luma8 and self.lib.fxSetLuma8(self.handle, 1)) or
                (luma_mixed and self.lib.fxSetLumaMode(self.handle, 2))):
            self.close()
            self._fail()
        self.embedded_shaders = embedded and bool(self.lib.fxUsesEmbeddedShaders(self.handle))
        self.adapter = self.lib.fxAdapter(self.handle)
        self.timing = Timing(-1, -1)

    def _fail(self):
        raise RuntimeError(self.lib.fxLastError().decode(errors="replace"))

    def close(self):
        if self.handle:
            self.lib.fxDestroy(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _inputs(self, a, b):
        if not self.handle:
            raise RuntimeError("D3D11 context is closed")
        validate(a, b)
        return cv2.cvtColor(a, cv2.COLOR_RGB2RGBA), cv2.cvtColor(b, cv2.COLOR_RGB2RGBA)

    def interpolate(self, a, b, model=None, *, flow_only=False):
        left, right = self._inputs(a, b)
        h, w = a.shape[:2]
        if flow_only and self.embedded_shaders and hasattr(self.lib, "fxInterpolateRGB"):
            return self._read_rgb(left, right, 2, a.shape)
        result = np.empty_like(left)
        weights = None
        if not flow_only:
            if model is None:
                model = load_model(GPU_MODEL)
            if any(model[k].shape != shape for k, shape in SHAPES.items()):
                raise ValueError("Invalid model shape")
            weights = np.concatenate([model[k].ravel() for k in SHAPES]).astype(np.float32)
        if self.lib.fxMidpoint(self.handle, w, h, left.ctypes.data, right.ctypes.data,
                               None if flow_only else weights.ctypes.data,
                               result.ctypes.data, ct.byref(self.timing)):
            self._fail()
        return cv2.cvtColor(result, cv2.COLOR_RGBA2RGB)

    def _read_rgb(self, left, right, multiplier, shape):
        h, w = left.shape[:2]
        rgb = np.empty(shape, dtype=np.uint8)
        if self.lib.fxInterpolateRGB(self.handle, w, h, left.ctypes.data, right.ctypes.data,
                                     multiplier, rgb.ctypes.data, rgb.nbytes, ct.byref(self.timing)):
            self._fail()
        return rgb

    def interpolate_batch(self, a, b, multiplier):
        """Pure flow, one estimate. Return (multiplier-1, H, W, 3) RGB in time order."""
        if not isinstance(multiplier, (int, np.integer)) or multiplier not in range(2, 7):
            raise ValueError("Expected an integer multiplier from 2 to 6")
        if not hasattr(self.lib, "fxInterpolate"):
            raise RuntimeError("Rebuild frayxel_gpu and the shaders for v0.6 batch interpolation")
        multiplier = int(multiplier)
        left, right = self._inputs(a, b)
        h, w = left.shape[:2]
        if self.embedded_shaders and hasattr(self.lib, "fxInterpolateRGB"):
            return self._read_rgb(left, right, multiplier, (multiplier - 1, h, w, 3))
        result = np.empty((multiplier - 1, h, w, 4), dtype=np.uint8)
        if self.lib.fxInterpolate(self.handle, w, h, left.ctypes.data, right.ctypes.data,
                                  multiplier, result.ctypes.data, result.nbytes, ct.byref(self.timing)):
            self._fail()
        # Convert all time slices in one pass, keeping a contiguous, owned RGB result.
        rgb = np.empty((multiplier - 1, h, w, 3), dtype=np.uint8)
        cv2.cvtColor(result.reshape(-1, w, 4), cv2.COLOR_RGBA2RGB, dst=rgb.reshape(-1, w, 3))
        return rgb

    def interpolate_next(self, b, multiplier):
        """Continue from the last pure-flow endpoint. Seed with interpolate_batch.

        Only the new endpoint is uploaded. After a seek, dimension change,
        model call or feature extraction, start again with a full pair.
        """
        if not self.handle:
            raise RuntimeError("D3D11 context is closed")
        if not hasattr(self.lib, "fxInterpolateNextRGB"):
            raise RuntimeError("Rebuild frayxel_gpu for sequential interpolation")
        if not isinstance(multiplier, (int, np.integer)) or multiplier not in range(2, 7):
            raise ValueError("Expected an integer multiplier from 2 to 6")
        multiplier = int(multiplier)
        validate(b, b)
        right = cv2.cvtColor(b, cv2.COLOR_RGB2RGBA)
        h, w = b.shape[:2]
        result = np.empty((multiplier - 1, h, w, 3), dtype=np.uint8)
        if self.lib.fxInterpolateNextRGB(self.handle, w, h, right.ctypes.data, multiplier,
                                         result.ctypes.data, result.nbytes, ct.byref(self.timing)):
            self._fail()
        return result

    def samples(self, a, b, indices):
        left, right = self._inputs(a, b)
        h, w = a.shape[:2]
        indices = np.asarray(indices)
        if (indices.ndim != 1 or not 1 <= len(indices) <= 65536 or indices.dtype.kind not in "iu"
                or indices.min() < 0 or indices.max() >= w * h):
            raise ValueError("Expected 1 to 65536 valid pixel indices")
        indices = np.ascontiguousarray(indices, dtype=np.uint32)
        records = np.empty((len(indices), 25), np.float32)
        if self.lib.fxSamples(self.handle, w, h, left.ctypes.data, right.ctypes.data,
                              indices.ctypes.data, len(indices), records.ctypes.data):
            self._fail()
        return records[:, :16].reshape(-1, 2, 8), records[:, 16:].reshape(-1, 3, 3)
