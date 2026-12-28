#pragma once
#include <stdint.h>
#include <stddef.h>

// Shared numeric constants from FXFG v0.9.1. No desktop backend declarations.
enum { FX_COLOR_SDR = 0, FX_COLOR_SCRGB = 1, FX_COLOR_HDR10_PQ = 2 };
enum { FX_MAX_FLOW_MULTIPLIER = 6, FX_MAX_OUTPUTS = 5 };
enum { FX_LUMA_FLOAT16 = 0, FX_LUMA_UNORM8 = 1, FX_LUMA_MIXED = 2 };
enum { FX_FORMAT_INPUT = 1, FX_FORMAT_OUTPUT = 2,
       FX_SDR_INPUT = FX_FORMAT_INPUT, FX_SDR_OUTPUT = FX_FORMAT_OUTPUT };
