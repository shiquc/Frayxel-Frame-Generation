#pragma once
#include "chart.h"
#include "frayxel_rt_d3d11.h"
#include <dxgi1_6.h>
#include <wrl/client.h>
#include <DirectXPackedVector.h>
#include <memory>
#include <sstream>
#include <stdexcept>

using Microsoft::WRL::ComPtr;

inline void check(HRESULT hr,const char* stage) {
    if (hr==S_OK) return;
    std::ostringstream s;
    s<<stage<<"  HRESULT=0x"<<std::hex<<unsigned(hr);
    throw std::runtime_error(s.str());
}

struct Engine {
    FxRtApi11& api;
    ID3D11Device* dev;
    ID3D11DeviceContext* ctx;
    bool pq;
    DXGI_FORMAT format;
    std::unique_ptr<FxRtStream11,decltype(FxRtApi11::destroy)> stream;
    ComPtr<ID3D11Texture2D> input,mid,readback;
    ComPtr<ID3D11ShaderResourceView> srv;
    ComPtr<ID3D11UnorderedAccessView> uav;
    uint64_t id=0;

    Engine(FxRtApi11& a,ID3D11Device* device,ID3D11DeviceContext* context,bool isPQ):
        api(a),dev(device),ctx(context),pq(isPQ),
        format(pq?DXGI_FORMAT_R10G10B10A2_UNORM:DXGI_FORMAT_R16G16B16A16_FLOAT),
        stream(nullptr,api.destroy) {
        FxRtCaps11 caps{sizeof(caps)};
        if(api.getCaps(dev,&caps)!=FXRT_OK || !(caps.flags & (pq?FXRT_CAP_HDR10_PQ:FXRT_CAP_SCRGB)))
            throw std::runtime_error("HDR capability missing");
        FxRtConfig11 cfg{sizeof(cfg)};
        cfg.options=pq?FXRT_HDR10_PQ:FXRT_SCRGB;
        FxRtStream11* s=nullptr;
        if(api.create(dev,&cfg,&s)!=FXRT_OK) throw std::runtime_error(api.lastError());
        stream.reset(s);
        uint32_t flags=0;
        if(api.queryFormat(s,format,&flags)!=FXRT_OK ||
           (flags&(FX_FORMAT_INPUT|FX_FORMAT_OUTPUT))!=(FX_FORMAT_INPUT|FX_FORMAT_OUTPUT))
            throw std::runtime_error("Texture format unsupported");
        D3D11_TEXTURE2D_DESC d{};
        d.Width=chartWidth; d.Height=chartHeight; d.Format=format; d.ArraySize=d.MipLevels=d.SampleDesc.Count=1;
        d.BindFlags=D3D11_BIND_SHADER_RESOURCE;
        check(dev->CreateTexture2D(&d,nullptr,&input),"input");
        check(dev->CreateShaderResourceView(input.Get(),nullptr,&srv),"SRV");
        d.BindFlags|=D3D11_BIND_UNORDERED_ACCESS;
        check(dev->CreateTexture2D(&d,nullptr,&mid),"output");
        check(dev->CreateUnorderedAccessView(mid.Get(),nullptr,&uav),"UAV");
        d.BindFlags=0; d.Usage=D3D11_USAGE_STAGING; d.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        check(dev->CreateTexture2D(&d,nullptr,&readback),"readback");
    }
    unsigned stride() const { return chartWidth*(pq?4:8); }
    void submit(const Bytes& data,bool first=false) {
        ctx->UpdateSubresource(input.Get(),0,nullptr,data.data(),stride(),0);
        FxRtInput11 in{sizeof(in)};
        in.current=srv.Get(); in.outputs[0]=uav.Get();
        in.frameId=++id; in.multiplier=2; in.outputMask=1;
        in.flags=first?FXRT_RESET_BEFORE:0;
        FxRtResult11 out{sizeof(out)};
        int rc=api.submit(stream.get(),&in,&out);
        if(rc<0) throw std::runtime_error(api.lastError());
        if(rc!=(first?FXRT_WARMUP:FXRT_OK) || (!first && (out.currentId!=id ||
                out.previousId!=id-1 || out.validMask!=1)))
            throw std::runtime_error("Unexpected submission state");
    }
    Bytes read() {
        Bytes pixels(size_t(chartHeight)*stride());
        ctx->CopyResource(readback.Get(),mid.Get());
        D3D11_MAPPED_SUBRESOURCE src{};
        check(ctx->Map(readback.Get(),0,D3D11_MAP_READ,0,&src),"Map");
        for (int y=0;y<chartHeight;++y)
            memcpy(pixels.data()+y*stride(),static_cast<unsigned char*>(src.pData)+y*src.RowPitch,stride());
        ctx->Unmap(readback.Get(),0);
        return pixels;
    }
    Bytes solid(unsigned value) const {
        Bytes data(size_t(chartHeight)*stride());
        if(pq) {
            uint32_t px=value|(value<<10)|(value<<20)|(3u<<30);
            for(size_t i=0;i<data.size();i+=4) memcpy(data.data()+i,&px,4);
        } else {
            auto v=DirectX::PackedVector::XMConvertFloatToHalf(float(value));
            uint16_t px[]={v,v,v,0x3c00};
            for(size_t i=0;i<data.size();i+=8) memcpy(data.data()+i,px,8);
        }
        return data;
    }
    void verify(const Chart& chart) {
        submit(solid(pq?512:4),true);
        submit(solid(pq?592:8));
        if(read()!=solid(pq?559:6)) throw std::runtime_error("Midpoint check failed");
        submit(chart.image,true);
        submit(chart.image);
        if(read()!=chart.image) throw std::runtime_error("Static chart changed");
        Bytes a,b;
        chart.draw(a,0); chart.draw(b,1);
        submit(a,true); submit(b);
        auto c=read();
        if(c==a || c==b) throw std::runtime_error("Motion test repeated endpoint");
        if(!pq) {
            for(size_t i=0;i<c.size();i+=2)
                if((c[i+1]&0x7c)==0x7c) throw std::runtime_error("Non-finite FP16");
        }
    }
};
