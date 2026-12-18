#pragma once
#include "../../native/dispatch_graph.h"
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
        output = outputFormat(input);
        model = std::string(argv[5]) == "model";
        n = model ? 2 : std::stoul(argv[5]);
        if (std::min(w, h) < 32 || std::max(w, h) > 16384 || n < 2 || n > 4)
            throw std::invalid_argument("Invalid size or multiplier");
        pitch = w * bytesPerPixel(input);
        pair = read(argv[6], size_t(pitch) * h * 2);
        result = argv[7];
        if (model) {
            auto data = read("weights.bin", sizeof(weights));
            std::memcpy(weights.data(), data.data(), data.size());
        }
        Graph graph(w, h, input, n, model ? weights.data() : nullptr);
        images = std::move(graph.images);
        passes = std::move(graph.passes);
    }

    size_t bytes() const { return size_t(pitch) * h; }
    void save(const Bytes &data) const {
        std::ofstream out(result, std::ios::binary);
        if (!out.write(reinterpret_cast<const char *>(data.data()), data.size()) || !out.flush())
            throw std::runtime_error("Cannot write output");
    }
};
} // namespace sdr
