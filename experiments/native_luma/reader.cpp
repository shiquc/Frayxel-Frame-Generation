// Reuse the V2 test host including slot retirement and GPU timestamp validation.
#define main native_test_main
#include "../../tests/realtime_native.cpp"
#undef main

static const unsigned char *source;
static void readRow(U *dest, U width, U y, U, U bytes, bool) {
    std::memcpy(dest, source + size_t(y)*width*bytes, width*bytes);
}

int main(int argc, char **argv) try {
    if (argc != 3) return 2;
    auto file = CreateFileA(argv[2], GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            nullptr, OPEN_EXISTING, 0, nullptr);
    require(file != INVALID_HANDLE_VALUE, "Open exchange file");
    auto mapping = CreateFileMappingW(file, nullptr, PAGE_READWRITE, 0, 0, nullptr);
    CloseHandle(file);
    require(mapping != nullptr, "Map exchange file");
    auto mem = static_cast<unsigned char*>(MapViewOfFile(mapping, FILE_MAP_ALL_ACCESS, 0, 0, 64u<<20));
    CloseHandle(mapping);
    require(mem != nullptr, "Map view");
    Test t;
    t.init(std::stoul(argv[1]));
    U w, h, n, mode, follow, lastMode = ~0u, previous = 0;
    while (std::cin >> w >> h >> n >> mode >> follow) {
        if (!w) break;
        auto fmt = mode == 1 ? t.rgb10 : mode == 2 ? t.float16 : t.rgba;
        const size_t length = size_t(w)*h*(mode == 2 ? 8 : 4);
        require(w <= 1920 && h <= 1280 && n >= 2 && n <= 6 && length*(n+1) <= (64u<<20),
                "Invalid request");
        if (mode != lastMode) {
            t.start(mode == 3, 0, false, mode == 1 ? FXRT_HDR10_PQ : mode == 2 ? FXRT_SCRGB : 0);
            lastMode = mode;
            previous = 0;
        }
        if (w != t.w || h != t.h || fmt != t.format) {
            t.resize(w, h, fmt);
            previous = 0;
        }
        if (!follow) {
            source = mem;
            t.frame(0, 1, n, 0, FXRT_RESET_BEFORE, false, readRow);
            previous = 1;
        }
        require(previous != 0, "Missing previous input");
        source = mem+length;
        auto output = t.frame(previous, previous+1, n, (1u << (n-1))-1, 0, false, readRow);
        ++previous;
        for (U i=0; i<n-1; ++i) {
            require(output[i].size()*4 == length, "Readback size");
            std::memcpy(mem+(i+2)*length, output[i].data(), length);
        }
        std::cout << "OK " << t.api.imageBytes(t.stream) << std::endl;
    }
    UnmapViewOfFile(mem);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
