#include "plan.h"
#include "../../tests/texture_host.h"

int main(int argc, char **argv) try {
    using namespace sdr;
    Plan p(argc, argv);
    Host host(FX_SHADER_STANDARD, p.adapter);
    std::wcerr << fxAdapter(host.direct.get()) << '\n';
    const DXGI_FORMAT formats[]{DXGI_FORMAT_R8G8B8A8_UNORM, DXGI_FORMAT_B8G8R8A8_UNORM,
                                DXGI_FORMAT_R10G10B10A2_UNORM, DXGI_FORMAT_R16G16B16A16_UNORM,
                                DXGI_FORMAT_R16G16B16A16_FLOAT};
    D3D11_TEXTURE2D_DESC d{};
    d.Width = p.w;
    d.Height = p.h;
    d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
    d.Format = formats[p.input];
    d.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11ShaderResourceView> in[2];
    for (U i = 0; i < 2; ++i) {
        ComPtr<ID3D11Texture2D> tex;
        D3D11_SUBRESOURCE_DATA data{p.pair.data() + i * p.bytes(), p.pitch, 0};
        check(host.device->CreateTexture2D(&d, &data, &tex));
        check(host.device->CreateShaderResourceView(tex.Get(), nullptr, &in[i]));
    }
    d.Format = formats[p.output];
    d.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    ComPtr<ID3D11Texture2D> out[3], staging;
    ComPtr<ID3D11UnorderedAccessView> views[3];
    ID3D11UnorderedAccessView *slots[3]{};
    for (U i = 0; i < p.n - 1; ++i) {
        check(host.device->CreateTexture2D(&d, nullptr, &out[i]));
        check(host.device->CreateUnorderedAccessView(out[i].Get(), nullptr, &views[i]));
        slots[i] = views[i].Get();
    }
    int rc = p.model ? fxMidpointD3D11(host.direct.get(), in[0].Get(), in[1].Get(), p.weights.data(), slots[0])
                     : fxInterpolateD3D11(host.direct.get(), in[0].Get(), in[1].Get(), p.n, slots, p.n - 1);
    if (rc) throw std::runtime_error(fxLastError());
    d.BindFlags = 0;
    d.Usage = D3D11_USAGE_STAGING;
    d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    check(host.device->CreateTexture2D(&d, nullptr, &staging));
    Bytes result(p.bytes() * (p.n - 1));
    for (U i = 0; i < p.n - 1; ++i) {
        host.ctx->CopyResource(staging.Get(), out[i].Get());
        D3D11_MAPPED_SUBRESOURCE data{};
        check(host.ctx->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &data));
        for (U y = 0; y < p.h; ++y)
            std::memcpy(result.data() + i * p.bytes() + y * p.pitch,
                        static_cast<uint8_t *>(data.pData) + y * data.RowPitch, p.pitch);
        host.ctx->Unmap(staging.Get(), 0);
    }
    p.save(result);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
