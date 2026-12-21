#pragma once
#include <atomic>
#include <filesystem>
#include <functional>
#include <string>

struct Cancelled {};
struct Run {
    static const wchar_t *caption, *prefix;
    bool preview = false;
    std::filesystem::path dir;
    std::function<void(std::wstring)> line;
    std::function<void(std::wstring, int)> status;
    std::atomic<bool> stop{false};
    void poll() const { if (stop) throw Cancelled{}; }
    int execute(bool smoke);
};
