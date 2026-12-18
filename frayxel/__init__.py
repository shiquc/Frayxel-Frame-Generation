"""Frayxel Frame Generation: two RGB images in, D3D11, D3D12 and Vulkan support 2x to 4x."""

__version__ = "0.7.0.dev5"

from .core import interpolate
from .model import load_model

__all__ = ["interpolate", "load_model"]
