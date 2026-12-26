#pragma once
#include <dxgiformat.h>
#include <array>

namespace sdr {
enum Format { RGBA8, BGRA8, RGB10, RGBA16, Half, Luma, ByteLuma };
inline constexpr std::array<DXGI_FORMAT, 7> dxgiFormats{
    DXGI_FORMAT_R8G8B8A8_UNORM, DXGI_FORMAT_B8G8R8A8_UNORM,
    DXGI_FORMAT_R10G10B10A2_UNORM, DXGI_FORMAT_R16G16B16A16_UNORM,
    DXGI_FORMAT_R16G16B16A16_FLOAT, DXGI_FORMAT_R16G16_FLOAT, DXGI_FORMAT_R8G8_UNORM
};
// Luma and ByteLuma are internal only. Only Vulkan realtime can opt into BGRA8 output.
constexpr Format outputFormat(Format input, bool bgraOutput = false) {
    return input == BGRA8 && !bgraOutput ? RGBA8 : input;
}
constexpr unsigned bytesPerPixel(Format f) { return f == ByteLuma ? 2 : f == Half || f == RGBA16 ? 8 : 4; }
}
