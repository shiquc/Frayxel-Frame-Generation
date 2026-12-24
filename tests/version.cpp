#include <windows.h>
#include "frayxel_rt.h"
#include <cstdlib>
#include <vector>

int wmain(int argc, wchar_t** argv) {
    if (argc != 5) return 1;
    HMODULE dll = LoadLibraryExW(argv[1], nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!dll) return 2;
    auto version = reinterpret_cast<FxGetVersionFn>(GetProcAddress(dll, "fxGetVersion"));
    if (!version) return 3;
    const auto actual = version();
    FreeLibrary(dll);

    DWORD ignored = 0;
    std::vector<BYTE> data(GetFileVersionInfoSizeW(argv[1], &ignored));
    if (data.empty() || !GetFileVersionInfoW(argv[1], 0, DWORD(data.size()), data.data())) return 4;
    VS_FIXEDFILEINFO* info = nullptr;
    UINT size = 0;
    if (!VerQueryValueW(data.data(), L"\\", reinterpret_cast<void**>(&info), &size) ||
        size < sizeof(*info)) return 5;
    const auto major = wcstoul(argv[2], nullptr, 10);
    const auto minor = wcstoul(argv[3], nullptr, 10);
    const auto patch = wcstoul(argv[4], nullptr, 10);
    return actual == ((major << 24) | (minor << 16) | patch) &&
           info->dwFileVersionMS == ((major << 16) | minor) &&
           info->dwFileVersionLS == (patch << 16) ? 0 : 6;
}
