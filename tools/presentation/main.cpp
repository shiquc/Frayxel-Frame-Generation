#include <frayxel_rt_d3d11.h>
#include <dxgi1_3.h>
#include <wrl/client.h>
#include <timeapi.h>
#include <string>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>

using Microsoft::WRL::ComPtr;
constexpr UINT W=1920, H=1080, warmup=60;
constexpr size_t bytes=W*H*4;
constexpr auto format=DXGI_FORMAT_R8G8B8A8_UNORM;

static void check(HRESULT hr) {
    if (hr != S_OK) {
        std::cerr << "HRESULT 0x" << std::hex << hr << "\n";
        throw std::runtime_error("DXGI/D3D11 unavailable or window occluded");
    }
}

static long long now() {
    LARGE_INTEGER stamp;
    QueryPerformanceCounter(&stamp);
    return stamp.QuadPart;
}

struct Frame {
    UINT id, slot, batch;
    long long start, before, after;
};
struct Batch { double gpu=-1; };
struct Resolution {
    MMRESULT rc=timeBeginPeriod(1);
    ~Resolution() { if (!rc) timeEndPeriod(1); }
};

int main(int argc, char** argv) try {
    if (argc!=6) throw std::runtime_error("present source.rgba out.csv multiplier fast frames");
    const int n=std::stoi(argv[3]), fast=std::stoi(argv[4]), count=std::stoi(argv[5]);
    if (n<1 || n>6 || fast<0 || fast>1 || count<60 || count>36000 || count%n)
        throw std::runtime_error("Need 1..6, 0/1, 60..36000 frames divisible by multiplier");
    if (std::ifstream(argv[2]).good()) throw std::runtime_error("Choose a new CSV name");
    std::vector<unsigned char> data(bytes*121);
    std::ifstream file(argv[1],std::ios::binary);
    if (!file.read((char*)data.data(),data.size()) || file.peek()!=EOF)
        throw std::runtime_error("Expected 121 RGBA8 frames");

    SetProcessDPIAware();
    RECT area{};
    SystemParametersInfo(SPI_GETWORKAREA,0,&area,0);
    HWND win=CreateWindowEx(WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW|WS_EX_TOPMOST,L"STATIC",
        L"Frayxel presentation test",WS_POPUP,area.right-490,area.bottom-280,480,270,
        nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    if (!win) throw std::runtime_error("Cannot create window");
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    check(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,
        D3D11_SDK_VERSION,&dev,nullptr,&ctx));
    ComPtr<IDXGIDevice> device;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIFactory2> factory;
    check(dev.As(&device));
    check(device->GetAdapter(&adapter));
    check(adapter->GetParent(IID_PPV_ARGS(&factory)));
    DXGI_ADAPTER_DESC desc{};
    check(adapter->GetDesc(&desc));
    std::wcout << desc.Description << " PCI " << std::hex << desc.VendorId << "-" << desc.DeviceId << std::dec << std::endl;

    DXGI_SWAP_CHAIN_DESC1 d{};
    d.Width=W; d.Height=H; d.Format=format; d.SampleDesc.Count=1;
    d.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount=3;
    d.Scaling=DXGI_SCALING_STRETCH; d.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    d.Flags=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
    ComPtr<IDXGISwapChain1> chain;
    ComPtr<IDXGISwapChain2> queue;
    check(factory->CreateSwapChainForHwnd(dev.Get(),win,&d,nullptr,nullptr,&chain));
    check(chain.As(&queue));
    check(queue->SetMaximumFrameLatency(1));
    HANDLE ready=queue->GetFrameLatencyWaitableObject();
    if (!ready) throw std::runtime_error("No latency handle");
    ComPtr<ID3D11Texture2D> back, input, generated[FX_MAX_OUTPUTS];
    ComPtr<ID3D11ShaderResourceView> srv;
    ComPtr<ID3D11UnorderedAccessView> uav[FX_MAX_OUTPUTS];
    check(chain->GetBuffer(0,IID_PPV_ARGS(&back)));
    D3D11_TEXTURE2D_DESC td{};
    td.Width=W; td.Height=H; td.Format=format; td.MipLevels=td.ArraySize=td.SampleDesc.Count=1;
    td.BindFlags=D3D11_BIND_SHADER_RESOURCE;
    check(dev->CreateTexture2D(&td,nullptr,&input));
    check(dev->CreateShaderResourceView(input.Get(),nullptr,&srv));
    td.BindFlags|=D3D11_BIND_UNORDERED_ACCESS;
    for (int i=0;i<n-1;++i) {
        check(dev->CreateTexture2D(&td,nullptr,&generated[i]));
        check(dev->CreateUnorderedAccessView(generated[i].Get(),nullptr,&uav[i]));
    }

    FxRtApi11 api{sizeof(api)};
    if (fxGetRealtimeApiD3D11(FXRT_ABI_V2,&api)!=FXRT_OK) throw std::runtime_error("SDK mismatch");
    FxRtConfig11 cfg{sizeof(cfg)};
    cfg.shaderVariant=fast?FXRT_PERFORMANCE:FXRT_STANDARD;
    cfg.options=FXRT_TIMING|(fast?FXRT_HALF_FLOW:0);
    FxRtStream11* s=nullptr;
    if (n>1 && api.create(dev.Get(),&cfg,&s)!=FXRT_OK) throw std::runtime_error(api.lastError());
    std::unique_ptr<FxRtStream11,decltype(api.destroy)> stream(s,api.destroy);
    const unsigned batches=(count+warmup)/n;
    std::vector<Batch> times(batches+1);
    std::vector<Frame> rows;
    rows.reserve(count+warmup);
    std::vector<DXGI_FRAME_STATISTICS> stats;
    stats.reserve(count+warmup+1);
    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    unsigned disjoint=0;
    auto sample=[&]() {
        DXGI_FRAME_STATISTICS st{};
        auto hr=chain->GetFrameStatistics(&st);
        if (hr==DXGI_ERROR_FRAME_STATISTICS_DISJOINT) {++disjoint;return;}
        check(hr);
        if (st.PresentCount && (stats.empty() || stats.back().PresentCount!=st.PresentCount))
            stats.push_back(st);
    };
    auto pump=[&]() {
        MSG msg;
        while (PeekMessage(&msg,nullptr,0,0,PM_REMOVE)) {
            TranslateMessage(&msg); DispatchMessage(&msg);
        }
        if (!IsWindow(win)) throw std::runtime_error("Window closed");
    };
    auto timing=[&]() {
        if (!s) return;
        FxRtTiming11 t{sizeof(t)};
        int rc;
        while ((rc=api.pollTiming(s,&t))==FXRT_OK)
            times.at(t.currentId-1).gpu=t.flowMs+t.fusionMs;
        if (rc!=FXRT_NOT_READY) throw std::runtime_error(api.lastError());
    };
    auto submit=[&](UINT b) {
        const int pos=b*n%240;
        const int source=pos>120?240-pos:pos;
        ctx->UpdateSubresource(input.Get(),0,nullptr,data.data()+source*bytes,W*4,0);
        if (!s) return;
        FxRtInput11 in{sizeof(in)};
        in.frameId=b+1; in.current=srv.Get(); in.multiplier=n; in.outputMask=(1u<<(n-1))-1;
        for (int j=0;j<n-1;++j) in.outputs[j]=uav[j].Get();
        FxRtResult11 out{sizeof(out)};
        if (api.submit(s,&in,&out)!=(b?FXRT_OK:FXRT_WARMUP)) throw std::runtime_error(api.lastError());
        if (b && (out.validMask!=in.outputMask || out.currentId!=b+1 || out.previousId!=b))
            throw std::runtime_error("Wrong frame pair or output mask");
    };
    submit(0);
    Resolution resolution;
    ShowWindow(win,SW_SHOWNOACTIVATE);
    for (UINT b=1;b<=batches;++b) {
        long long start=0;
        for (int j=0;j<n;++j) {
            auto end=now()+2*freq.QuadPart;
            for (;;) {
                pump();
                DWORD state=WaitForSingleObject(ready,1);
                if (!rows.empty()) sample();
                if (state==WAIT_OBJECT_0) break;
                if (state!=WAIT_TIMEOUT || now()>end) throw std::runtime_error("Frame wait failed");
            }
            timing();
            if (!j) {start=now();submit(b);}
            ctx->CopyResource(back.Get(),j==n-1?input.Get():generated[j].Get());
            Frame row{0,UINT(j+1),b,start,now()};
            check(chain->Present(1,0));
            row.after=now();
            check(chain->GetLastPresentCount(&row.id));
            rows.push_back(row);
        }
    }
    const auto end=now()+freq.QuadPart;
    do {
        pump();sample();timing();
        if (!stats.empty() && stats.back().PresentCount==rows.back().id && (!s || times.back().gpu>=0)) break;
        Sleep(1);
    } while(now()<end);
    DestroyWindow(win);
    CloseHandle(ready);
    std::wcout<<"Submitted "<<rows.size()<<" observed "<<stats.size()<<" disjoint "<<disjoint<<std::endl;
    std::ofstream out(argv[2]);
    out<<"index,n,fast,batch,slot,present_id,start_qpc,before_qpc,after_qpc,hz_qpc,gpu_ms,display_refresh,sync_refresh,sync_qpc\n";
    size_t k=0;
    for (int i=0;i<int(rows.size());++i) {
        const auto& r=rows[i];
        out<<i-int(warmup)<<','<<n<<','<<fast<<','<<r.batch<<','<<r.slot<<','<<r.id<<','
           <<r.start<<','<<r.before<<','<<r.after<<','<<freq.QuadPart<<','<<times[r.batch].gpu<<',';
        while (k<stats.size() && stats[k].PresentCount<r.id) ++k;
        if (k<stats.size() && stats[k].PresentCount==r.id) {
            auto &st=stats[k++];
            out<<st.PresentRefreshCount<<','<<st.SyncRefreshCount<<','<<st.SyncQPCTime.QuadPart;
        } else out<<",,";
        out<<'\n';
    }
    out.close();
    return out && !stats.empty()?0:2;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<"\n";
    return 1;
}
