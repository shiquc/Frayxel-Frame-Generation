"""Frayxel Frame Generation: two RGB images in, D3D11 supports 2x to 4x."""

__version__ = "0.6.11.dev1"

from .core import interpolate
from .model import load_model

__all__ = ["interpolate", "load_model"]
