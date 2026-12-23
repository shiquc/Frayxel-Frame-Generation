#define main runTests
#include "../../tests/realtime_native.cpp"
#undef main
#include <fstream>

int main(int argc, char** argv) try {
    if (argc != 3 || std::string(argv[2]) != "performance") return runTests(argc, argv);
    Test t;
    t.init(std::stoul(argv[1]));
    t.start(true);
    t.resize(641, 359, t.rgba);
    t.frame(0, 1, 4, 0, FXRT_RESET_BEFORE);
    auto out = t.frame(1, 2, 4, 7);
    std::ofstream f("out.bin", std::ios::binary);
    for (unsigned i = 0; i < 3; ++i)
        f.write(reinterpret_cast<const char*>(out[i].data()), out[i].size()*4);
    return f.flush() ? 0 : 3;
} catch (const std::exception& e) {
    std::cerr << e.what();
    return 1;
}
