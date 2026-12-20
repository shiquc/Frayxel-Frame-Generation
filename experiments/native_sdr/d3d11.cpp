#include "plan.h"
#include "../../tests/texture_host.h"

int main(int argc, char **argv) try {
    using namespace sdr;
    Plan p(argc, argv);
    Host host(FX_SHADER_STANDARD, p.adapter);
    if (p.color) {
        host.direct.reset(fxCreateD3D11Ex(FX_SHADER_STANDARD, host.device.Get(), p.color));
        if (!host.direct) throw std::runtime_error(fxLastError());
    }
    std::wcerr << fxAdapter(host.direct.get()) << '\n';
    D3D11_TEXTURE2D_DESC d{};
    d.Width = p.w;
    d.Height = p.h;
    d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
    d.Format = dxgiFormats[p.input];
    d.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11ShaderResourceView> in[2];
    for (U i = 0; i < 2; ++i) {
        ComPtr<ID3D11Texture2D> tex;
        D3D11_SUBRESOURCE_DATA data{p.pair.data() + i * p.bytes(), p.pitch, 0};
        check(host.device->CreateTexture2D(&d, &data, &tex));
        check(host.device->CreateShaderResourceView(tex.Get(), nullptr, &in[i]));
    }
    d.Format = dxgiFormats[p.output];
    d.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    ComPtr<ID3D11Texture2D> out[FX_MAX_OUTPUTS], staging;
    ComPtr<ID3D11UnorderedAccessView> views[FX_MAX_OUTPUTS];
    ID3D11UnorderedAccessView *slots[FX_MAX_OUTPUTS]{};
    for (U i = 0; i < p.n - 1; ++i) {
        check(host.device->CreateTexture2D(&d, nullptr, &out[i]));
        check(host.device->CreateUnorderedAccessView(out[i].Get(), nullptr, &views[i]));
        slots[i] = views[i].Get();
    }
    auto submit = [&] {
        int rc = p.model
                     ? fxMidpointD3D11(host.direct.get(), in[0].Get(), in[1].Get(), p.weights.data(), slots[0])
                     : fxInterpolateD3D11(host.direct.get(), in[0].Get(), in[1].Get(), p.n, slots, p.n - 1);
        if (rc) throw std::runtime_error(fxLastError());
    };
    if (p.bench) {
        ComPtr<ID3D11Query> clock;
        ComPtr<ID3D11Query> stamps[Plan::batches + 1];
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
        check(host.device->CreateQuery(&q, &clock));
        q.Query = D3D11_QUERY_TIMESTAMP;
        for (auto &stamp : stamps)
            check(host.device->CreateQuery(&q, &stamp));
        host.ctx->Begin(clock.Get());
        host.ctx->End(stamps[0].Get());
        for (U i = 0; i < Plan::batches; ++i) {
            submit();
            host.ctx->End(stamps[i + 1].Get());
        }
        host.ctx->End(clock.Get());
        host.ctx->Flush();
        auto readTime = [&](ID3D11Query *q, auto &value) {
            HRESULT hr;
            while ((hr = host.ctx->GetData(q, &value, sizeof(value), D3D11_ASYNC_GETDATA_DONOTFLUSH)) == S_FALSE)
                SwitchToThread();
            check(hr);
        };
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT frequency{};
        readTime(clock.Get(), frequency);
        if (frequency.Disjoint || !frequency.Frequency) throw std::runtime_error("Disjoint GPU clock");
        uint64_t ticks[Plan::batches + 1]{};
        for (U i = 0; i <= Plan::batches; ++i)
            readTime(stamps[i].Get(), ticks[i]);
        p.times(ticks, 1000.0 / frequency.Frequency);
    } else
        submit();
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
