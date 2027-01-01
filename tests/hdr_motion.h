#pragma once
#include <cstdint>

// Odd sizes exercise partial motion cells, all four borders and a coarse
// search parent. Two-pixel fixed marks sit over a translating texture.
namespace hdrMotion {
constexpr uint32_t width = 409, height = 223;
inline void row(uint32_t *dst, uint32_t w, uint32_t y, uint32_t id, uint32_t, bool fp16) {
    for (uint32_t x = 0; x < w; ++x) {
        const uint32_t u = x + 19 * id;
        uint32_t t = ((u / 9 * 37 + y / 13 * 51) ^ (u / 37 * 65)) & 255;
        if (x % 41 < 2 && y % 57 < 31) t = 197;
        if (fp16) {
            // Signed scRGB, R in [-0.5,-0.25], G in [2,8], B in [1,4].
            dst[2*x] = (0xb800u - 4*t) | ((0x4000u + 8*t) << 16);
            dst[2*x+1] = 0x3c003c00u + 8*t;
        } else {
            dst[x] = 0xc0000000u | ((280 + 2*t) * 0x100401u);
        }
    }
}
inline bool inRange(const uint32_t *src, uint32_t w, bool fp16) {
    for (uint32_t x = 0; x < w; ++x) {
        if (fp16) {
            const uint32_t r = src[2*x] & 65535, g = src[2*x] >> 16, b = src[2*x+1] & 65535;
            if (r < 0xb3fe || r > 0xb802 || g < 0x3ffe || g > 0x4802 ||
                b < 0x3bfe || b > 0x4402 || (src[2*x+1] >> 16) != 0x3c00) return false;
        } else {
            if ((src[x] >> 30) != 3) return false;
            for (uint32_t shift = 0; shift < 30; shift += 10) {
                const auto code = (src[x] >> shift) & 1023;
                if (code < 278 || code > 792) return false;
            }
        }
    }
    return true;
}
} // namespace hdrMotion
