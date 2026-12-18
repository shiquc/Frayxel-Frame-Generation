#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

// One fixed pair of native images per probe. Only the test harness stages
// images. Each backend records this dispatch graph against device images.
namespace sdr {
using U = uint32_t;
using Bytes = std::vector<uint8_t>;
enum Format { RGBA8, BGRA8, RGB10, RGBA16, Half, Luma };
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

inline Bytes read(const std::string &file, size_t expected = 0) {
    std::ifstream in(file, std::ios::binary | std::ios::ate);
    if (!in || in.tellg() <= 0) throw std::runtime_error("Cannot read " + file);
    Bytes data(static_cast<size_t>(in.tellg()));
    if ((expected && data.size() != expected) ||
        !in.seekg(0).read(reinterpret_cast<char *>(data.data()), data.size()))
        throw std::runtime_error("Invalid size " + file);
    return data;
}

struct Plan {
    U adapter, w, h, n, pitch;
    Format input, output;
    std::vector<Image> images;
    std::vector<Pass> passes;
    Bytes pair;
    std::array<float, 121> weights{};
    bool model;
    std::string result;

    Plan(int argc, char **argv) {
        if (argc != 8)
            throw std::invalid_argument(
                "adapter width height rgba8|bgra8|rgb10|rgba16|half 2|3|4|model pair.bin out.bin");
        adapter = std::stoul(argv[1]);
        w = std::stoul(argv[2]);
        h = std::stoul(argv[3]);
        std::string format = argv[4];
        if (format == "rgb10")
            input = RGB10;
        else if (format == "rgba8")
            input = RGBA8;
        else if (format == "bgra8")
            input = BGRA8;
        else if (format == "rgba16")
            input = RGBA16;
        else if (format == "half")
            input = Half;
        else
            throw std::invalid_argument("Unsupported SDR format");
        output = input == BGRA8 ? RGBA8 : input;
        model = std::string(argv[5]) == "model";
        n = model ? 2 : std::stoul(argv[5]);
        if (std::min(w, h) < 32 || std::max(w, h) > 16384 || n < 2 || n > 4)
            throw std::invalid_argument("Invalid size or multiplier");
        pitch = w * (input == Half || input == RGBA16 ? 8 : 4);
        pair = read(argv[6], size_t(pitch) * h * 2);
        result = argv[7];
        if (model) {
            auto data = read("weights.bin", sizeof(weights));
            std::memcpy(weights.data(), data.data(), data.size());
        }
        images = {{w, h, input}, {w, h, input}};
        for (U i = 1; i < n; ++i)
            images.push_back({w, h, output});
        build();
    }

    size_t bytes() const { return size_t(pitch) * h; }
    void save(const Bytes &data) const {
        std::ofstream out(result, std::ios::binary);
        if (!out.write(reinterpret_cast<const char *>(data.data()), data.size()) || !out.flush())
            throw std::runtime_error("Cannot write output");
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
