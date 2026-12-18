"""Frayxel Frame Generation: two RGB images in, D3D11 supports 2x to 4x."""

__version__ = "0.7.0.dev2"

from .core import interpolate
from .model import load_model

__all__ = ["interpolate", "load_model"]
