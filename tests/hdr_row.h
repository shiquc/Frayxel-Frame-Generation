#pragma once
#include <cstdint>

// Uniform endpoints, followed by the expected linear-light midpoint.
// ST 2084 codes 512 and 592 average to 559.039 (code-space mean 552).
inline void hdrRow(uint32_t *dst, uint32_t width, uint32_t, uint32_t id, uint32_t, bool fp16) {
    for (uint32_t x = 0; x < width; ++x) {
        if (fp16) {
            // R = -0.25, G = 12.5, B = 4/8/6, A = 1.
            dst[2*x] = 0x4a40b400u;
            dst[2*x+1] = 0x3c000000u | (id == 1 ? 0x4400u : id == 2 ? 0x4800u : 0x4600u);
        } else {
            uint32_t code = id == 1 ? 512 : id == 2 ? 592 : 559;
            dst[x] = 0xc0000000u | (code * 0x100401u);
        }
    }
}
