#include "host.h"
#include <filesystem>

int main(int argc, char **argv) try {
    Api api{sizeof(api)};
#ifdef FRAYXEL_DYNAMIC
    wchar_t exe[32768];
    DWORD len = GetModuleFileNameW(nullptr, exe, 32768);
    if (!len || len >= 32768) throw std::runtime_error("Cannot locate executable");
    auto path = std::filesystem::path(exe).parent_path() / dllName;
    std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> dll(
        LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32),
        FreeLibrary);
    auto get = dll ? reinterpret_cast<GetApi>(GetProcAddress(dll.get(), symbol)) : nullptr;
#else
    auto get = direct;
#endif
    Host host;
    host.open(argc > 1 ? std::stoul(argv[1]) : 0);
    host.resize(321, 181, Host::rgba);
    FxRtCaps caps{sizeof(caps)};
    FxRtConfig c{sizeof(c)};
    Stream *raw = nullptr;
    if (get && get(FXRT_ABI_V2, &api) == FXRT_OK && api.abiVersion == FXRT_ABI_V2 &&
        api.structSize >= sizeof(api) && api.getCaps &&
        api.create && api.destroy && api.record && api.submitted && api.retire && api.cancel && api.lastError &&
        host.caps(api, &caps) == FXRT_OK && caps.maxFlowMultiplier >= 6) {
        if (caps.flags & FXRT_CAP_TIMING) c.options |= FXRT_TIMING;
        if (host.create(api, c, &raw)) std::cerr << api.lastError() << '\n';
    }
    std::unique_ptr<Stream, decltype(api.destroy)> stream(raw, api.destroy);
    if (!raw) std::cerr << "Missing or incompatible SDK: originals only\n";
    U id = 0, total = 0;
    for (U count : {1u, 1u, 3u, 0u, 2u, 1u, 1u, 4u, 5u}) {
        host.begin();
        host.fill(++id);
        auto in = host.input(id, count ? count + 1 : 2, (1u << count) - 1);
        if (id == 6) in.flags = FXRT_RESET_BEFORE;
        FxRtResult r{sizeof(r)};
        if (raw) {
            int rc = api.record(raw, &in, &r);
            if (rc < 0 || rc == FXRT_NOT_READY) throw std::runtime_error(api.lastError());
        }
        // If the list is discarded instead, call cancel. A real presenter
        // rotates slots and polls retire before reuse. Only this demo waits.
        host.submit();
        int status = raw ? host.commit(api, raw, in.slot) : FXRT_OK;
        host.wait();
        if (status || (raw && api.retire(raw, in.slot))) throw std::runtime_error(api.lastError());
        for (U j = 0; j < count; ++j)
            if (r.validMask & (1u << j)) {
                std::cout << "generated " << r.previousId << "->" << id << " at " << j + 1 << "/"
                          << in.multiplier << '\n';
                ++total;
            }
        std::cout << "original " << id << '\n';
    }
    std::cout << "generated total: " << total << '\n';
    return raw && total != 16 ? 1 : 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
