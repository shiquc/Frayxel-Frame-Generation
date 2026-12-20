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
    U adapter, w, h, n, pitch, color = FX_COLOR_SDR;
    Format input, output;
    std::vector<Image> images;
    Bytes pair;
    std::array<float, 121> weights{};
    bool model, bench, selfTest;
    static constexpr U batches = 48;
    void times(const uint64_t *ticks, double ms, uint64_t mask = ~uint64_t(0)) const {
        for (U i = 8; i < batches; ++i)
            std::cout << ((ticks[i + 1] - ticks[i]) & mask) * ms << '\n';
    }
    std::string result;

    Plan(int argc, char **argv) {
        selfTest = argc == 3 && std::string(argv[2]) == "--self-test";
        bench = argc == 9 && std::string(argv[8]) == "--bench";
        if (!selfTest && argc != 8 && !bench)
            throw std::invalid_argument(
                "adapter width height rgba8|bgra8|rgb10|rgba16|half|scrgb|hdr10 2|3|4|5|6|model pair.bin out.bin [--bench]");
        adapter = std::stoul(argv[1]);
        w = selfTest ? 1024 : std::stoul(argv[2]);
        h = selfTest ? 64 : std::stoul(argv[3]);
        std::string format = selfTest ? "rgb10" : argv[4];
        if (format == "scrgb") {
            input = Half;
            color = FX_COLOR_SCRGB;
        } else if (format == "hdr10") {
            input = RGB10;
            color = FX_COLOR_HDR10_PQ;
        } else if (format == "rgb10")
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
            throw std::invalid_argument("Unsupported format");
        output = outputFormat(input);
        model = !selfTest && std::string(argv[5]) == "model";
        n = selfTest ? 4 : model ? 2 : std::stoul(argv[5]);
        if (std::min(w, h) < 32 || std::max(w, h) > 16384 || n < 2 || n > FX_MAX_FLOW_MULTIPLIER)
            throw std::invalid_argument("Invalid size or multiplier");
        pitch = w * bytesPerPixel(input);
        if (selfTest) {
            pair.resize(bytes() * 2);
            for (U i = 0; i < w*h*2; ++i) {
                U x = i % w;
                U rgb = x | ((1023-x) << 10) | (((17*x) % 1024) << 20) | (3u << 30);
                std::memcpy(pair.data()+4*i, &rgb, 4);
            }
        } else {
            pair = read(argv[6], bytes() * 2);
            result = argv[7];
        }
        if (model) {
            auto data = read("weights.bin", sizeof(weights));
            std::memcpy(weights.data(), data.data(), data.size());
        }
        images = {{w,h,input}, {w,h,input}};
        images.resize(n+1, {w,h,output});
    }

    size_t bytes() const { return size_t(pitch) * h; }
    void save(const Bytes &data) const {
        if (selfTest) {
            if (data.size() != bytes() * (n-1)) throw std::runtime_error("Wrong batch size");
            for (U i = 0; i < n-1; ++i)
                if (std::memcmp(data.data()+i*bytes(), pair.data(), bytes()))
                    throw std::runtime_error("RGB10A2 ramp mismatch");
            std::cout << "PASS: 1024 levels preserved in all three RGB10A2 outputs\n";
            return;
        }
        std::ofstream out(result, std::ios::binary);
        if (!out.write(reinterpret_cast<const char *>(data.data()), data.size()) || !out.flush())
            throw std::runtime_error("Cannot write output");
    }
};
} // namespace sdr
