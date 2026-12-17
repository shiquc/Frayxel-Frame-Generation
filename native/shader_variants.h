#pragma once

#include <d3dcompiler.h>
#include <wrl/client.h>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>

namespace fxshader {
using Microsoft::WRL::ComPtr;

// Build-time DXBC and custom HLSL use the same entry points, defines and flags.
enum Pass { Luma, Shrink, Estimate, Coarse, Fine, Compose, Flow, Gather, Timed, Count };
struct Variant {
    const char* entry;
    D3D_SHADER_MACRO defines[3];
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

inline ComPtr<ID3DBlob> compile(const std::string& source, Pass pass) {
    const auto& v = variants[pass];
    ComPtr<ID3DBlob> code, diagnostics;
    HRESULT hr = D3DCompile(source.data(), source.size(), nullptr, v.defines, nullptr, v.entry,
                            "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &diagnostics);
    if (FAILED(hr)) {
        if (diagnostics) throw std::runtime_error(static_cast<const char*>(diagnostics->GetBufferPointer()));
        throw std::runtime_error(std::string("Cannot compile ") + v.entry);
    }
    return code;
}

struct Bytes {
    const unsigned char* data;
    size_t size;
};
struct Bundle {
    Bytes source;
    Bytes passes[Count];
};
} // namespace fxshader
