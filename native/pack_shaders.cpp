#include "shader_variants.h"

#include <iostream>
#include <sstream>

namespace {
void emit(std::ostream& out, const std::string& id, const void* data, size_t length) {
    const auto* bytes = static_cast<const unsigned char*>(data);
    out << "static constexpr unsigned char " << id << "[] = {";
    for (size_t i = 0; i < length; ++i) {
        if (i % 32 == 0) out << '\n';
        out << static_cast<unsigned>(bytes[i]) << ',';
    }
    out << "\n};\n";
}
} // namespace

int wmain(int argc, wchar_t** argv) try {
    if (argc != 6) return 2;
    std::ostringstream out;
    out << "namespace fxshader {\n";
    for (int i = 1; i <= 2; ++i) {
        const std::string prefix = i == 1 ? "standard" : "performance";
        auto source = fxshader::readSource(argv[i]);
        emit(out, prefix + "Source", source.data(), source.size());
        // Only built-in shaders use the extra dispatch and its SRV bindings.
        source.insert(0, "#define FX_AUTO_CUT 1\n");
#ifdef FX_AUTO_PAN
        source.insert(0, "#define FX_PAN_SUPPORT 5u\n");
#endif
#ifdef FX_PACK_RANKED_FLOW
        source.insert(0, "#define FX_RANKED_FLOW 1\n");
#endif
        for (int j = 0; j < fxshader::Count; ++j) {
            auto code = fxshader::compile(source, static_cast<fxshader::Pass>(j), true);
            emit(out, prefix + std::to_string(j), code->GetBufferPointer(), code->GetBufferSize());
        }
        // Only the passes which consume image colors need HDR variants.
#ifdef FX_PACK_HDR_EDGES
        source.insert(0, "#define FX_HDR_EDGES 1\n");
#endif
        bool hdr[fxshader::Count]{};
        for (auto pass : {fxshader::Luma, fxshader::HalfLuma, fxshader::DetectCut, fxshader::Flow,
                          fxshader::Timed, fxshader::SingleTime, fxshader::HalfFlow,
                          fxshader::HalfPair, fxshader::HalfSingleTime, fxshader::PhasePair,
                          fxshader::PhaseSingle, fxshader::HalfPhasePair, fxshader::HalfPhaseSingle}) {
            hdr[pass] = true;
            auto code = fxshader::compile("#define FX_HDR 1\n" + source, pass, true);
            emit(out, prefix + "Hdr" + std::to_string(pass), code->GetBufferPointer(), code->GetBufferSize());
        }
        out << "static constexpr Bundle " << prefix << " = {{" << prefix << "Source, sizeof("
            << prefix << "Source)}, {\n";
        for (int j = 0; j < fxshader::Count; ++j)
            out << "{" << prefix << j << ", sizeof(" << prefix << j << ")},\n";
        out << "}, {\n";
        for (int j = 0; j < fxshader::Count; ++j) {
            if (hdr[j]) out << "{" << prefix << "Hdr" << j << ", sizeof(" << prefix << "Hdr" << j << ")},\n";
            else out << "{nullptr, 0},\n";
        }
        out << "}};\n";
    }
    const auto source = fxshader::readSource(argv[3]);
    auto balanced = fxshader::compile(source, fxshader::Luma, true);
    out << "#define FX_EMBED_BALANCED 1\n";
    emit(out, "balancedLuma", balanced->GetBufferPointer(), balanced->GetBufferSize());
    auto half = fxshader::compile("#define FX_HALF_FLOW 1\n" + source, fxshader::Luma, true);
    out << "#define FX_EMBED_COMPACT_HALF 1\n";
    emit(out, "compactHalfLuma", half->GetBufferPointer(), half->GetBufferSize());
    const auto lines = fxshader::readSource(argv[4]);
    for (auto entry : {"lineProfiles", "lineConsensus", "correctLines"}) {
        auto code = fxshader::compileEntry(lines, {entry, {}}, D3DCompile);
        emit(out, entry, code->GetBufferPointer(), code->GetBufferSize());
    }
#ifdef FX_PACK_RANKED_FLOW
    out << "#define FX_EMBED_RANKED_FLOW 1\n";
    const auto folder = std::filesystem::path(argv[1]).parent_path() / "ranked_flow";
    for (std::string pass : {"search", "rank", "confidence", "smooth"}) {
        auto shader = fxshader::readSource(folder / (pass + ".hlsl"));
        auto code = fxshader::compileEntry(shader, {"main", {}}, D3DCompile);
        emit(out, "ranked_" + pass, code->GetBufferPointer(), code->GetBufferSize());
    }
#endif
    out << "}\n";
    std::ofstream file;
    file.exceptions(std::ios::failbit | std::ios::badbit);
    file.open(std::filesystem::path(argv[5]), std::ios::binary);
    file << out.str();
    file.close();
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
