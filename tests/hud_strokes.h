#pragma once
#include <cstdint>

namespace hud {
constexpr unsigned width = 385, height = 217;
constexpr uint32_t ink = 0xff57c598u;

inline bool stroke(unsigned x, unsigned y) {
    return x % 41 < 2 && y % 57 < 31;
}

// Fixed mid-tone strokes over a texture panning by eleven pixels per frame.
inline void row(uint32_t* dst, unsigned w, unsigned y, unsigned id, unsigned, bool) {
    for (unsigned x = 0; x < w; ++x) {
        unsigned u = x + 11 * id;
        unsigned gray = ((u / 9 * 37 + y / 13 * 51) ^ (u / 37 * 65)) & 255;
        dst[x] = stroke(x, y) ? ink : 0xff000000u | (gray * 0x010101u);
    }
}

inline bool preserved(const void* data, unsigned pitch) {
    unsigned good = 0, total = 0;
    for (unsigned y = 0; y < height; ++y) {
        auto line = static_cast<const uint8_t*>(data) + y * pitch;
        for (unsigned x = 0; x < width; ++x) {
            if (!stroke(x, y)) continue;
            ++total;
            bool close = true;
            for (unsigned c = 0; c < 3; ++c) {
                int diff = line[4*x+c] - int((ink >> (8*c)) & 255);
                close &= diff >= -8 && diff <= 8;
            }
            good += close;
        }
    }
    // Leave room for driver variation. The original path retained about 7%.
    return total && 5 * good >= total;
}
} // namespace hud
