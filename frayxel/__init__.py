"""Frayxel Frame Generation: two RGB images in, one intermediate image out."""

from .core import interpolate
from .model import load_model

__all__ = ["interpolate", "load_model"]
