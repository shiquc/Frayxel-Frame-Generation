#pragma once

#include <d3dcompiler.h>
#include <wrl/client.h>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>

namespace fxshader {
using Microsoft::WRL::ComPtr;

// Common shader entry points. The packer specializes two passes below.
enum Pass { Luma, Shrink, Estimate, Coarse, Fine, Compose, Flow, Gather, Timed, Sparse, Rgb, RgbPair, PixelArt, WideMotion,
            HalfLuma, HalfRefine, HalfFlow, HalfPair, HalfRgb, HalfRgbPair, SingleTime, HalfSingleTime, DetectCut,
            PhaseSingle, PhasePair, HalfPhaseSingle, HalfPhasePair, Count };
struct Variant {
    const char* entry;
    D3D_SHADER_MACRO defines[6];
};
inline constexpr Variant variants[] = {
    {"luminance", {}},
    {"shrink", {}},
    {"estimate", {}},
    {"estimate", {{"FX_FLOW_COARSE", "1"}}},
    {"estimate", {{"FX_FINE_GRID", "1"}}},
    {"compose", {}},
    {"compose", {{"FX_FLOW_ONLY", "1"}}},
    {"gather", {}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}}},
    {"estimate", {{"FX_SPARSE_GRID", "1"}}},
    {"packRgb", {{"FX_FLOW_ONLY", "1"}, {"FX_PACK_RGB", "1"}}},
    {"packRgb", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_TIMED_PAIR", "1"},
                 {"FX_PACK_RGB", "1"}}},
    {"sprite", {{"FX_PIXEL_ART", "1"}}},
    {"estimate", {{"FX_FLOW_COARSE", "1"}, {"FX_PAIRED_COARSE", "1"}, {"FX_WIDE_MOTION", "1"}}},
    {"luminance", {{"FX_HALF_FLOW", "1"}}},
    {"estimate", {{"FX_SPARSE_GRID", "1"}, {"FX_HALF_REFINE", "1"}}},
    {"compose", {{"FX_FLOW_ONLY", "1"}, {"FX_HALF_FLOW", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_TIMED_PAIR", "1"},
                   {"FX_HALF_FLOW", "1"}}},
    {"packRgb", {{"FX_FLOW_ONLY", "1"}, {"FX_PACK_RGB", "1"}, {"FX_HALF_FLOW", "1"}}},
    {"packRgb", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_TIMED_PAIR", "1"},
                 {"FX_PACK_RGB", "1"}, {"FX_HALF_FLOW", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_HALF_FLOW", "1"}}},
    {"detectCut", {}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_CUSTOM_PHASES", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_CUSTOM_PHASES", "1"}, {"FX_TIMED_PAIR", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_CUSTOM_PHASES", "1"}, {"FX_HALF_FLOW", "1"}}},
    {"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"}, {"FX_CUSTOM_PHASES", "1"},
                   {"FX_TIMED_PAIR", "1"}, {"FX_HALF_FLOW", "1"}}},
};
static_assert(sizeof(variants) / sizeof(variants[0]) == Count);

inline std::string readSource(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    std::streamoff length = input.tellg();
    if (length <= 0) throw std::runtime_error("Missing or empty shader: " + path.string());
    std::string source(static_cast<size_t>(length), '\0');
    if (!input.seekg(0).read(source.data(), length))
        throw std::runtime_error("Could not read shader: " + path.string());
    return source;
}

inline ComPtr<ID3DBlob> compileEntry(const std::string& source, const Variant& v,
                                    decltype(&D3DCompile) compiler) {
    ComPtr<ID3DBlob> code, diagnostics;
    HRESULT hr = compiler(source.data(), source.size(), nullptr, v.defines, nullptr, v.entry,
                           "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &diagnostics);
    if (FAILED(hr)) {
        if (diagnostics) throw std::runtime_error(static_cast<const char*>(diagnostics->GetBufferPointer()));
        throw std::runtime_error(std::string("Cannot compile ") + v.entry);
    }
    return code;
}

inline ComPtr<ID3DBlob> compile(const std::string& source, Pass pass, bool embedded = false,
#ifdef FX_OPTIONAL_COMPILER
                                decltype(&D3DCompile) compiler = nullptr) {
    if (!compiler) throw std::runtime_error("Custom HLSL requires D3DCompiler_47.dll");
#else
                                decltype(&D3DCompile) compiler = D3DCompile) {
#endif
    // Embedded shaders can change group sizes and bind a second output.
    // Keep the 8x8 single-output contract for custom HLSL.
    constexpr Variant paired{"estimate", {{"FX_FLOW_COARSE", "1"}, {"FX_PAIRED_COARSE", "1"}}};
    constexpr Variant timedPair{"composeAt", {{"FX_FLOW_ONLY", "1"}, {"FX_TIMED", "1"},
                                                 {"FX_TIMED_PAIR", "1"}}};
    const auto& v = !embedded ? variants[pass] : pass == Coarse ? paired :
                    pass == Timed ? timedPair : variants[pass];
    return compileEntry(source, v, compiler);
}

struct Bytes {
    const unsigned char* data;
    size_t size;
};
struct Bundle {
    Bytes source;
    Bytes passes[Count];
    Bytes hdr[Count];
};
} // namespace fxshader
