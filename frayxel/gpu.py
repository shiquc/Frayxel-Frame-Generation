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
    lib.fxSamples.argtypes = pair + [ptr, ct.c_uint, ptr]
    lib.fxSamples.restype = ct.c_int
    return lib


class D3D11:
    """Reuse one instance per worker, on a single thread."""

    def __init__(self, adapter=-1, *, shader=None, performance=False, luma8=False, luma_mixed=False):
        if luma8 and luma_mixed:
            raise ValueError("Choose either 8-bit or mixed luminance")
        if performance and shader is not None:
            raise ValueError("Choose either performance mode or a custom shader")
        self.lib = load_library()
        if luma8 and not hasattr(self.lib, "fxSetLuma8"):
            raise RuntimeError("Rebuild frayxel_gpu for --luma8")
        if luma_mixed and not hasattr(self.lib, "fxSetLumaMode"):
            raise RuntimeError("Rebuild frayxel_gpu for --luma-mixed")
        self.luma8 = luma8
        self.luma_mixed = luma_mixed
        if performance:
            shader = Path(self.lib._name).with_name("midpoint-performance.hlsl")
            if not shader.is_file():
                raise FileNotFoundError("Rebuild frayxel_assets for performance mode")
        self.custom_shader = shader is not None
        shader = (Path(shader) if self.custom_shader else Path(__file__).with_name("midpoint.hlsl")).resolve()
        self.handle = self.lib.fxCreate(str(shader), adapter)
        if not self.handle:
            self._fail()
        if ((luma8 and self.lib.fxSetLuma8(self.handle, 1)) or
                (luma_mixed and self.lib.fxSetLumaMode(self.handle, 2))):
            self.close()
            self._fail()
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

    def interpolate_batch(self, a, b, multiplier):
        """Pure flow, one estimate. Return (multiplier-1, H, W, 3) RGB in time order."""
        if not isinstance(multiplier, (int, np.integer)) or multiplier not in (2, 3, 4):
            raise ValueError("Expected an integer multiplier of 2, 3 or 4")
        if not hasattr(self.lib, "fxInterpolate"):
            raise RuntimeError("Rebuild frayxel_gpu and the shaders for v0.6 batch interpolation")
        multiplier = int(multiplier)
        left, right = self._inputs(a, b)
        h, w = left.shape[:2]
        result = np.empty((multiplier - 1, h, w, 4), dtype=np.uint8)
        if self.lib.fxInterpolate(self.handle, w, h, left.ctypes.data, right.ctypes.data,
                                  multiplier, result.ctypes.data, result.nbytes, ct.byref(self.timing)):
            self._fail()
        return result[..., :3].copy()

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
