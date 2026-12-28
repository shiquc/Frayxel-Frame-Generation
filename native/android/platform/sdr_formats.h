#pragma once

#include <array>

namespace sdr {
enum Format { RGBA8, BGRA8, RGB10, RGBA16, Half, Luma, ByteLuma };

// Luma and ByteLuma are internal only. Only Vulkan realtime can opt into BGRA8 output.
constexpr Format outputFormat(Format input, bool bgraOutput = false) {
    return input == BGRA8 && !bgraOutput ? RGBA8 : input;
}
constexpr unsigned bytesPerPixel(Format f) { return f == ByteLuma ? 2 : f == Half || f == RGBA16 ? 8 : 4; }
}
