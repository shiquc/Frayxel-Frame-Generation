#include "texture_host.h"
#include <d3dcompiler.h>

int wmain(int argc, wchar_t** argv) try {
    if (argc < 2) throw std::runtime_error("Missing edge precision shader");
    Host host(FX_SHADER_STANDARD, argc > 2 ? std::stoul(argv[2]) : 0);
    Pair probe(host, 8, 4);
    UINT settings[128] = {800, 448};
    D3D11_BUFFER_DESC desc{sizeof(settings), D3D11_USAGE_IMMUTABLE, D3D11_BIND_CONSTANT_BUFFER};
    D3D11_SUBRESOURCE_DATA data{settings};
    ComPtr<ID3D11Buffer> constants;
    check(host.device->CreateBuffer(&desc, &data, &constants));
    host.ctx->CSSetConstantBuffers(0, 1, constants.GetAddressOf());
    host.ctx->CSSetUnorderedAccessViews(2, 1, probe.output.GetAddressOf(), nullptr);
    Pixels expected;
    for (UINT y = 0; y < 4; ++y)
        for (UINT x = 0; x < 8; ++x)
            for (bool flag : {x < 2, x >= 6, x >= 4, x >= 4})
                expected.push_back(flag ? 255 : 0);

    const D3D_SHADER_MACRO hdr[] = {{"FX_HDR", "1"}, {"FX_HDR_EDGES", "1"}, {nullptr, nullptr}};
    for (bool high : {false, true}) {
        ComPtr<ID3DBlob> code, errors;
        HRESULT hr = D3DCompileFromFile(argv[1], high ? hdr : nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                                        "checkEdges", "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &errors);
        if (FAILED(hr) && errors) std::cerr << static_cast<const char*>(errors->GetBufferPointer());
        check(hr);
        ComPtr<ID3D11ComputeShader> shader;
        check(host.device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &shader));
        host.ctx->CSSetShader(shader.Get(), nullptr, 0);
        host.ctx->Dispatch(1, 1, 1);
        probe.compare(expected);
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
