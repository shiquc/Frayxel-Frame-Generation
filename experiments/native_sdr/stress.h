#pragma once
#include "plan.h"
#include <windows.h>
#include <psapi.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
#include <chrono>
#include <thread>

namespace sdr::stress {
constexpr uint64_t budget = 64ull << 20;
struct Scene {
    U w, h;
    Format fmt;
    U pixel(U frame, U x, U y) const {
        x += frame * 12;
        U r = (x * 3 + y * 5) & 255, g = ((x / 7 + y / 9) % 2) * 175 + 30, b = (x * 7 + y * 3) & 255;
        if (fmt == RGB10) return (3u << 30) | ((b * 4 + 3) << 20) | ((g * 4 + 2) << 10) | (r * 4 + 1);
        return 0xff000000u | (b << 16) | (g << 8) | r;
    }
};
constexpr Scene scenes[] = {{257, 141, RGBA8}, {640, 360, RGB10}, {1280, 720, RGBA8}, {1920, 1080, RGB10}};
constexpr U side = 8, stride = 256, block = side * stride, total = 9 * block;
using Patch = std::array<U, side * side>;
inline void require(bool ok, const char *what) {
    if (!ok) throw std::runtime_error(what);
}
struct Job {
    U slot, scene, pair, rotate;
    double *micros;
    template <class Bind> int timed(Bind bind) const {
        if (!micros) return bind();
        using Clock = std::chrono::steady_clock;
        auto start = Clock::now();
        auto status = bind();
        *micros = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
        return status;
    }
    U a() const { return pair / 2; }
    U b() const { return pair % 2; }
    U dest(U i) const { return 2 + (i + rotate) % 3; }
    U offset(U i) const { return (slot * 3 + i) * block; }
};
struct Stats {
    Microsoft::WRL::ComPtr<IDXGIAdapter3> adapter;
    explicit Stats(const LUID *id, bool profile) {
        if (profile) {
            std::cout << "round,slot,width,height,resize,bind_us\n";
            return;
        }
        Microsoft::WRL::ComPtr<IDXGIFactory4> factory;
        if (id && SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&factory))))
            factory->EnumAdapterByLuid(*id, IID_PPV_ARGS(&adapter));
        std::cout << "seconds,batches,resizes,busy_checks,private_bytes,handles,local_bytes,nonlocal_bytes,"
                     "scratch_bytes\n";
    }
    void log(double elapsed, U rounds, U resized, uint64_t scratch) {
        PROCESS_MEMORY_COUNTERS_EX mem{};
        DWORD handles;
        require(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&mem),
                                     sizeof(mem)) &&
                    GetProcessHandleCount(GetCurrentProcess(), &handles),
                "Process counters failed");
        std::cout << elapsed << ',' << 3 * rounds << ',' << resized << ',' << 6 * rounds << ','
                  << mem.PrivateUsage << ',' << handles;
        for (auto group : {DXGI_MEMORY_SEGMENT_GROUP_LOCAL, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL}) {
            DXGI_QUERY_VIDEO_MEMORY_INFO info{};
            std::cout << ',';
            if (adapter && SUCCEEDED(adapter->QueryVideoMemoryInfo(0, group, &info)))
                std::cout << info.CurrentUsage;
        }
        std::cout << "," << scratch << std::endl;
    }
};

struct Options {
    U seconds;
    bool profile, pinned = false;
};
inline Options options(const char *arg) {
    std::string input(arg);
    if (input == "pinned") return {0, true, true};
    if (input == "profile") return {0, true};
    require(!input.empty() && input.find_first_not_of("0123456789") == std::string::npos,
            "Expected a nonnegative duration in seconds");
    return {std::stoul(input), false};
}

// Timed runs group three slots into one submission. The quick test also
// submits each slot separately with no intermediate host wait.
template <class Host> void run(Host &host, Options config, const LUID *id) {
    using Clock = std::chrono::steady_clock;
    const auto [seconds, profile, pinned] = config;
    const bool quick = !seconds && !profile;
    Stats stats(id, profile);
    Patch reference[4][4][3]{};
    bool seen[4][4]{};
    auto start = Clock::now();
    double next = 0;
    U resized = 0;
    for (U round = 0;; ++round) {
        auto tick = Clock::now();
        Job jobs[3];
        double micros[3]{};
        host.begin();
        for (U s = 0; s < 3; ++s) {
            // A host with three known sizes can reserve a slot per size.
            U scene = pinned ? s + 1 : (round / 16 + s) % 4;
            jobs[s] = {s, scene, (round + s) % 4, round % 3, profile ? &micros[s] : nullptr};
            host.record(jobs[s]);
            if (quick && round % 2 && s < 2) host.advance(s);
            if (!pinned && round && round % 16 == 0) ++resized;
        }
        require(host.bytes() > 0 && host.bytes() <= budget, "Bad live scratch usage");
        auto data = host.submit();
        for (auto job : jobs) {
            const auto sc = scenes[job.scene];
            for (U i = 0; i < 3; ++i) {
                Patch actual;
                for (U y = 0; y < side; ++y)
                    std::memcpy(&actual[y * side], data + job.offset(i) + y * stride, side * sizeof(U));
                auto &ref = reference[job.scene][job.pair][i];
                if (job.a() == job.b()) {
                    for (U y = 0; y < side; ++y)
                        for (U x = 0; x < side; ++x)
                            require(actual[y * side + x] == sc.pixel(job.a(), sc.w / 2 + x, sc.h / 2 + y),
                                    "Static sample mismatch");
                }
                if (seen[job.scene][job.pair])
                    require(ref == actual, "Motion sample changed across rebind");
                else
                    ref = actual;
            }
            auto &frames = reference[job.scene][job.pair];
            if (job.a() != job.b()) require(frames[0] != frames[2], "Motion outputs unexpectedly identical");
            seen[job.scene][job.pair] = true;
        }
        host.unmap();
        auto elapsed = std::chrono::duration<double>(Clock::now() - start).count();
        if (profile) {
            if (round >= 64)
                for (const auto &j : jobs) {
                    auto sc = scenes[j.scene];
                    std::cout << round << ',' << j.slot << ',' << sc.w << ',' << sc.h << ','
                              << (!pinned && round % 16 == 0) << ',' << micros[j.slot] << '\n';
                }
            if (round == 1087) break;
            continue;
        }
        bool done = round >= 63 && elapsed >= seconds;
        if (elapsed >= next || done) {
            stats.log(elapsed, round + 1, resized, host.bytes());
            next = elapsed + 5;
        }
        if (done) break;
        if (quick && round == 31) host.release();
        if (seconds) std::this_thread::sleep_until(tick + std::chrono::milliseconds(50));
    }
    host.release();
    require(!host.bytes(), "Scratch still charged after release");
}
} // namespace sdr::stress
