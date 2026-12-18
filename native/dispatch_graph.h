#pragma once
#include "sdr_formats.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <cmath>

#include <stdexcept>
#include <string>
#include <vector>

namespace sdr {
using U = uint32_t;

struct Image {
    U w, h;
    Format format;
};
struct Settings {
    U w, h, coarse, pure;
    float weights[124]{};
};
static_assert(sizeof(Settings) == 512);
struct Pass {
    const char *name;
    const char *entry;
    Settings data;
    U x, y;
    std::array<U, 4> inputs;
    U slot, output;
};

struct Graph {
    U w, h, n;
    Format input, output;
    std::vector<Image> images;
    std::vector<Pass> passes;
    std::array<float, 121> weights{};
    bool model;

    Graph(U width, U height, Format format, U multiplier, const float *params)
        : w(width), h(height), n(multiplier), input(format), output(outputFormat(format)),
          model(params != nullptr) {
        if (std::min(w, h) < 32 || std::max(w, h) > 16384 || n < 2 || n > 4 || (model && n != 2))
            throw std::invalid_argument("Invalid size, multiplier or model");
        if (model) {
            for (size_t i = 0; i < weights.size(); ++i) {
                if (!std::isfinite(params[i])) throw std::invalid_argument("Non-finite model weight");
                weights[i] = params[i];
            }
        }
        images = {{w, h, input}, {w, h, input}};
        for (U i = 1; i < n; ++i)
            images.push_back({w, h, output});
        build();
    }

    void build() {
        std::vector<U> levels;
        U x = w, y = h;
        for (;;) {
            U id = U(images.size());
            images.push_back({x, y, Luma});
            images.push_back({(x + 3) / 4, (y + 3) / 4, Half});
            auto name = levels.empty() ? "luma" : "shrink";
            passes.push_back({name,
                              levels.empty() ? "luminance" : "shrink",
                              {x, y, 0, 0},
                              (x + 7) / 8,
                              (y + 7) / 8,
                              {0, 1, levels.empty() ? 0 : levels.back(), 0},
                              0,
                              id});
            levels.push_back(id);
            if (levels.size() == 6 || std::min(x, y) < 40) break;
            x = (x + 1) / 2;
            y = (y + 1) / 2;
        }
        U prior = 0;
        for (auto it = levels.rbegin(); it != levels.rend(); ++it) {
            U id = *it;
            auto dim = images[id];
            bool large = std::max(dim.w, dim.h) > 400;
            bool paired = !prior && !model;
            U tile = paired ? 16 : 32;
            auto name = paired           ? "coarse"
                        : prior && large ? (id == levels.front() ? "fine" : "sparse")
                                         : "search";
            passes.push_back({name,
                              "estimate",
                              {dim.w, dim.h, prior ? 0u : 1u, 0},
                              (dim.w + tile - 1) / tile,
                              (dim.h + tile - 1) / tile,
                              {0, 1, id, prior},
                              1,
                              id + 1});
            prior = id + 1;
        }
        for (U i = 1; i < n; ++i) {
            Settings settings{w, h, 0, model ? 0u : 1u};
            if (model) std::copy(weights.begin(), weights.end(), settings.weights);
            bool timed = 2 * i != n;
            if (timed) {
                settings.weights[121] = float(i) / n;
                settings.weights[122] = float(n - i) / n;
            }
            passes.push_back({timed   ? "phase"
                              : model ? "model"
                                      : "flow",
                              timed ? "composeAt" : "compose",
                              settings,
                              (w + 7) / 8,
                              (h + 7) / 8,
                              {0, 1, 0, prior},
                              2,
                              i + 1});
        }
    }
};
} // namespace sdr
