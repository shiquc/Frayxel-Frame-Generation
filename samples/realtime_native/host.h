#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>
#include <string>
using U = uint32_t;
static U pixel(U x, U y, U id) {
    U p = x + 3 * id;
    return 0xff000000u | ((p * 7 + y * 17) & 255) | (((p ^ y) * 13 & 255) << 8) |
           (((p / 7 + y / 5) * 23 & 255) << 16);
}
static void fillRow(U *dest, U w, U y, U id, U bytes, bool halfFloat) {
    for (U x = 0; x < w; ++x) {
        U value = pixel(x, y, id);
        if (bytes == 4)
            dest[x] = value;
        else {
            uint16_t channels[4]{};
            for (U j = 0; j < 4; ++j) {
                U v = (value >> (8 * j)) & 255;
                // Positive, finite half-floats within [0,1], or UNORM16.
                channels[j] = uint16_t(halfFloat ? 0x3000 + 12 * v : 257 * v);
            }
            std::memcpy(dest + 2 * x, channels, sizeof(channels));
        }
    }
}
#ifdef SAMPLE_VULKAN
#include "host_vk.h"
#else
#include "host12.h"
#endif
