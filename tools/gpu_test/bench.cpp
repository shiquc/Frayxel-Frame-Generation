#include "../common/runner.h"
#include "pixel_diff.h"
#include "frayxel_rt_d3d11.h"
#include <wrl/client.h>
#include <winternl.h>
#include <d3dkmthk.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <vector>

#ifdef FX_PIXEL_DIAG
constexpr bool diagnostic=true;
#else
constexpr bool diagnostic=false;
#endif
#ifdef FX_PRECISE_TEST
constexpr int engineCount=4;
const wchar_t* Run::prefix=L"Frayxel-Precise";
const wchar_t* Run::caption=L"Frayxel    precise 对照实验  •  D3D11";
#else
constexpr int engineCount=2;
const wchar_t* Run::prefix=diagnostic?L"Frayxel-Diag":L"Frayxel";
const wchar_t* Run::caption=diagnostic?L"Frayxel    像素差异诊断  •  D3D11":L"Frayxel    GPU 对比测试  •  D3D11";
#endif
namespace {
using Microsoft::WRL::ComPtr;
using namespace std;
using Clock = chrono::steady_clock;
using Pixels = vector<unsigned>;
using View = ComPtr<ID3D11UnorderedAccessView>;
constexpr int warmup = 6, rounds = 24;

void check(HRESULT hr) {
    if (FAILED(hr)) {
        ostringstream ss;
        ss << "D3D11/DXGI HRESULT 0x" << hex << unsigned(hr);
        throw runtime_error(ss.str());
    }
}

struct Engine {
    HMODULE module{};
    FxRtApi11 api{sizeof(api)};
    FxRtSubmitPhases11Fn custom{};
    void open(const filesystem::path& file) {
        module = LoadLibraryExW(file.c_str(), nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!module) throw runtime_error("Cannot load engine/" + file.filename().string() +
                                         " Win32=" + to_string(GetLastError()));
        auto get = reinterpret_cast<FxRtGetApi11Fn>(GetProcAddress(module,"fxGetRealtimeApiD3D11"));
        custom = reinterpret_cast<FxRtSubmitPhases11Fn>(GetProcAddress(module,"fxSubmitPhasesD3D11"));
        if (!get || !custom || get(FXRT_ABI_V2, &api) != FXRT_OK || api.abiVersion != FXRT_ABI_V2)
            throw runtime_error("Missing Frayxel D3D11 V2 exports");
    }
    ~Engine() { if (module) FreeLibrary(module); }
};

enum class Scene { Move, Still, Cut };
struct Case {
    UINT w, h;
    Scene scene;
    wstring label() const {
        return to_wstring(w) + L"x" + to_wstring(h) +
            (scene == Scene::Move ? L" 运动" : scene == Scene::Cut ? L" 硬切" : L" 静止");
    }
};

// Integer-only procedural texture, a moving foreground and a stationary reticle.
// All PCs use the same inputs. No game footage, files, capture or networking.
unsigned pixel(UINT x, UINT y, Case c, UINT frame) {
    if (c.scene == Scene::Cut) return frame ? 0xffffffffu : 0xff000000u;
    if (c.scene == Scene::Still) frame = 0;
    int u = int(x*1920/c.w), v = int(y*1080/c.h);
    if ((abs(u-960)<2 && abs(v-540)<16) || (abs(v-540)<2 && abs(u-960)<16))
        return 0xff00ffffu;
    int dx = u-820-48*int(frame), dy = v-620+16*int(frame);
    bool front = dx*dx*4 + dy*dy < 340*340 || (abs(dx+dy/2-160)<7 && abs(dy)<370);
    UINT sx = front ? x + c.w - frame*c.w/40 : x + frame*c.w/20;
    UINT sy = front ? y + frame*c.h*16/1080 : y + frame*c.h/90;
    UINT a = (sx/6)*0x85ebca6bu ^ (sy/6)*0xc2b2ae35u;
    a = (a ^ (a>>16))*0x7feb352du;
    UINT b = ((a>>22)&31) + (((sx/87)^(sy/53))&1)*34 + ((sx+sy*3)%89)/3;
    UINT edge = (sx%87<3 || sy%53<2) ? 32 : 0;
    UINT r = (front ? 145 : 25) + b + edge/2;
    UINT g = (front ? 55 : 83) + b + edge;
    UINT blue = (front ? 20 : 110) + b + edge;
    return 0xff000000u | r | (g<<8) | (blue<<16);
}

struct Timing { double flow, fusion; };
struct Batch {
    Run& job;
    Case c;
    ID3D11Device* device;
    ID3D11DeviceContext* ctx;
    Engine* engines;
    ComPtr<ID3D11ShaderResourceView> inputs[2];
    ComPtr<ID3D11Texture2D> images[5], staging;
    View views[5];
    using Stream = unique_ptr<FxRtStream11, decltype(FxRtApi11::destroy)>;
    vector<Stream> streams;
    uint64_t id = 0;
    int verified = 0;
    Batch(Run& run, Case test, ID3D11Device* dev, ID3D11DeviceContext* context, Engine* versions)
        : job(run), c(test), device(dev), ctx(context), engines(versions) {
        D3D11_TEXTURE2D_DESC d{};
        d.Width=c.w; d.Height=c.h;
        d.ArraySize=d.MipLevels=d.SampleDesc.Count=1;
        d.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
        d.BindFlags=D3D11_BIND_SHADER_RESOURCE;
        Pixels pixels(size_t(c.w)*c.h);
        for (UINT f=0; f<2; ++f) {
            job.poll();
            for (UINT y=0; y<c.h; ++y) for (UINT x=0; x<c.w; ++x)
                pixels[y*c.w+x]=pixel(x,y,c,f);
            ComPtr<ID3D11Texture2D> texture;
            D3D11_SUBRESOURCE_DATA data{pixels.data(), c.w*4, 0};
            check(dev->CreateTexture2D(&d,&data,&texture));
            check(dev->CreateShaderResourceView(texture.Get(),nullptr,&inputs[f]));
        }
        d.BindFlags |= D3D11_BIND_UNORDERED_ACCESS;
        for (int i=0; i<5; ++i) {
            check(dev->CreateTexture2D(&d,nullptr,&images[i]));
            check(dev->CreateUnorderedAccessView(images[i].Get(),nullptr,&views[i]));
        }
        d.BindFlags=0; d.Usage=D3D11_USAGE_STAGING; d.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        check(dev->CreateTexture2D(&d,nullptr,&staging));
    }
    void setup(bool fast) {
        streams.clear();
        for (int k=0;k<engineCount;++k) {
            FxRtConfig11 config{sizeof(config)};
            config.shaderVariant=fast ? FXRT_PERFORMANCE : FXRT_STANDARD;
            config.options=FXRT_TIMING | (fast ? FXRT_HALF_FLOW : 0);
            auto& api=engines[k].api;
            FxRtStream11* s=nullptr;
            if (api.create(device,&config,&s)) throw runtime_error(api.lastError());
            streams.emplace_back(s,api.destroy);
        }
    }
    Timing run(int k, UINT n, const FxRtPhases* times=nullptr, UINT selection=0) {
        job.poll();
        auto& api=engines[k].api;
        auto s=streams[k].get();
        FxRtInput11 in{sizeof(in),FXRT_RESET_BEFORE,n,0,++id,0,inputs[0].Get()};
        FxRtResult11 out{sizeof(out)};
        if (api.submit(s,&in,&out)!=FXRT_WARMUP) throw runtime_error(api.lastError());
        in.flags=0; in.frameId=++id; in.current=inputs[1].Get();
        UINT mask=selection ? selection : (1u<<(n-1))-1;
        in.outputMask=mask;
        for (UINT i=0;i<n-1;++i) if (mask & (1u<<i)) in.outputs[i]=views[i].Get();
        if (times) in.multiplier=in.outputMask=0;
        int status=times ? engines[k].custom(s,&in,times,&out) : api.submit(s,&in,&out);
        if (status) throw runtime_error(api.lastError());
        if (out.validMask!=mask || out.currentId!=id || out.previousId!=id-1)
            throw runtime_error("Output ID/mask mismatch");
        ctx->Flush();
        FxRtTiming11 t{sizeof(t)};
        auto deadline=Clock::now()+chrono::seconds(10);
        while ((status=api.pollTiming(s,&t))==FXRT_NOT_READY) {
            job.poll();
            if (Clock::now()>deadline) throw runtime_error("GPU timer timeout or disjoint timestamp");
            SwitchToThread();
        }
        if (status || t.currentId!=id || t.previousId!=id-1 || t.validMask!=mask ||
            !(t.flowMs>0 && t.fusionMs>0 && isfinite(t.flowMs+t.fusionMs)))
            throw runtime_error("Invalid timestamp");
        return {t.flowMs,t.fusionMs};
    }
    void verify(UINT n, const FxRtPhases* times=nullptr) {
        run(0,n,times);
        vector<Pixels> ref(n-1,Pixels(size_t(c.w)*c.h));
        for (UINT i=0;i<n-1;++i) {
            ctx->CopyResource(staging.Get(),images[i].Get());
            D3D11_MAPPED_SUBRESOURCE map{};
            check(ctx->Map(staging.Get(),0,D3D11_MAP_READ,0,&map));
            for (UINT y=0;y<c.h;++y)
                memcpy(ref[i].data()+y*c.w,static_cast<char*>(map.pData)+y*map.RowPitch,c.w*4);
            ctx->Unmap(staging.Get(),0);
            const float clear[4]{};
            ctx->ClearUnorderedAccessViewFloat(views[i].Get(),clear);
        }
        run(1,n,times);
        for (UINT i=0;i<n-1;++i) {
            ctx->CopyResource(staging.Get(),images[i].Get());
            D3D11_MAPPED_SUBRESOURCE map{};
            check(ctx->Map(staging.Get(),0,D3D11_MAP_READ,0,&map));
            UINT y=0;
            for (;y<c.h;++y)
                if (memcmp(ref[i].data()+y*c.w,static_cast<char*>(map.pData)+y*map.RowPitch,c.w*4)) break;
            ctx->Unmap(staging.Get(),0);
            if (y!=c.h) throw runtime_error(string(times?"custom":"fixed")+" X"+to_string(n)+
                " pixel mismatch slot="+to_string(i)+" row="+to_string(y));
            ++verified;
        }
        if (n==2) {
            bool same=true;
            for (UINT y=0;y<c.h && same;++y) for (UINT x=0;x<c.w;++x)
                if (ref[0][y*c.w+x]!=pixel(x,y,c,0)) { same=false; break; }
            if (same != (c.scene!=Scene::Move)) throw runtime_error("Unexpected midpoint/endpoint match");
        }
    }
};

#include "diagnose.inl"

double percentile(vector<double> x, double p) {
    sort(x.begin(),x.end());
    double at=p*double(x.size()-1);
    size_t i=size_t(at);
    return x[i]+(at-double(i))*(x[min(i+1,x.size()-1)]-x[i]);
}
wstring score(const vector<Timing>& a,const vector<Timing>& b) {
    vector<double> ta,tb,fa,fb;
    for (auto t:a) { ta.push_back(t.flow+t.fusion); fa.push_back(t.fusion); }
    for (auto t:b) { tb.push_back(t.flow+t.fusion); fb.push_back(t.fusion); }
    wostringstream s;
    for (double p:{0.50,0.95}) {
        double x=percentile(ta,p), y=percentile(tb,p);
        s << fixed << setprecision(3) << x << "/" << y << " " << showpos << setprecision(1)
          << 100*(y/x-1) << noshowpos << "%   ";
    }
    s << setprecision(3) << percentile(fa,.5) << "/" << percentile(fb,.5);
    return s.str();
}
#ifdef FX_PRECISE_TEST
#include "precise.inl"
#endif
// Some indirect displays advertise the physical GPU's name a second time.
bool displayOnly(LUID luid) {
    D3DKMT_OPENADAPTERFROMLUID open{luid};
    if (D3DKMTOpenAdapterFromLuid(&open)!=0) return false;
    D3DKMT_ADAPTERTYPE type{};
    D3DKMT_QUERYADAPTERINFO info{open.hAdapter,KMTQAITYPE_ADAPTERTYPE,&type,sizeof(type)};
    auto status=D3DKMTQueryAdapterInfo(&info);
    D3DKMT_CLOSEADAPTER close{open.hAdapter};
    (void)D3DKMTCloseAdapter(&close);
    return status==0 && (!type.RenderSupported || type.IndirectDisplayDevice || type.SoftwareDevice);
}
wstring describe(IDXGIAdapter1* adapter) {
    DXGI_ADAPTER_DESC1 desc{};
    check(adapter->GetDesc1(&desc));
    wostringstream s;
    s << desc.Description << "  PCI " << hex << desc.VendorId << "-" << desc.DeviceId << dec
      << L"  专用显存 " << (desc.DedicatedVideoMemory>>20) << L" MiB";
    LARGE_INTEGER v{};
    if (SUCCEEDED(adapter->CheckInterfaceSupport(__uuidof(IDXGIDevice),&v)))
        s << L"  驱动 " << HIWORD(v.HighPart) << "." << LOWORD(v.HighPart) << "."
          << HIWORD(v.LowPart) << "." << LOWORD(v.LowPart);
    return s.str();
}
wstring wide(const char* text) {
    int len=MultiByteToWideChar(CP_UTF8,0,text,-1,nullptr,0);
    if (len<=1) return L"未知错误";
    wstring result(len,L'\0');
    MultiByteToWideChar(CP_UTF8,0,text,-1,result.data(),len);
    result.pop_back();
    return result;
}
} // namespace

int Run::execute(bool smoke) {
    auto start=Clock::now();
    Engine engines[engineCount];
#ifdef FX_PRECISE_TEST
    line(L"Frayxel precise v1 | D3D11 V2 | SDR RGBA8 | 固定合成场景 v1");
    line(L"A 原版 0.7.5，B 分块 64x32，C 原版 + precise，D 分块 + precise。仅标准档成对合成的 start、next、q 改动。");
    line(L"每项逐字节比较。slot、坐标从 0 起。RGB>1 表示任一颜色通道差值超过 1 的像素数。");
    line(smoke ? L"仅快速自检。" : L"运动标准档 X3、X6 各预热 6 轮、计时 24 轮，四版轮换。单位 ms，负值更快。");
    engines[2].open(dir/L"engine"/L"precise.dll");
    engines[3].open(dir/L"engine"/L"tile_precise.dll");
#else
    if (diagnostic) {
        line(L"Frayxel Pixel Diagnostic v1 | D3D11 V2 | SDR RGBA8 | Windows x64");
        line(L"A 原版 v0.7.5 / B 分块实验 64x32 | 固定合成场景 v1 | 严格逐字节校验");
        line(smoke ? L"仅快速自检。" : L"复查 1080p 运动 X3 和首轮有差异的各组。只诊断画面，不计性能。");
        line(L"slot 和坐标均从 0 开始。误差单位为 8 位码值，RGB>1 为任一颜色通道相差超过 1 的像素数。");
    } else {
        line(L"Frayxel GPU Test v1 | D3D11 V2 | SDR RGBA8 | Windows x64");
        line(L"A 原版 v0.7.5 / B 分块实验 64x32 | 固定合成场景 v1 | 单位 ms");
        line(smoke ? L"仅自检，不用于评估性能" : L"预热 6 轮，计时 24 轮，交替 A/B。负值表示 B 更快。");
        line(L"每次生成全部中间帧。总时间含光流与合成，不含游戏渲染及显示。");
    }
#endif
    engines[0].open(dir/L"engine"/L"baseline.dll");
    engines[1].open(dir/L"engine"/L"tile.dll");
    for (int i=0;i<engineCount;++i) for (int j=0;j<i;++j)
        if (engines[i].api.submit==engines[j].api.submit) throw runtime_error("Duplicate engine");
    ComPtr<IDXGIFactory1> factory;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    vector<ComPtr<IDXGIAdapter1>> cards;
    for (UINT i=0;;++i) {
        ComPtr<IDXGIAdapter1> adapter;
        auto hr=factory->EnumAdapters1(i,&adapter);
        if (hr==DXGI_ERROR_NOT_FOUND) break;
        check(hr);
        DXGI_ADAPTER_DESC1 d{};
        check(adapter->GetDesc1(&d));
        if (d.Flags & (DXGI_ADAPTER_FLAG_SOFTWARE | DXGI_ADAPTER_FLAG_REMOTE)) continue;
        if (displayOnly(d.AdapterLuid)) continue;
        bool seen=false;
        for (const auto& card:cards) {
            DXGI_ADAPTER_DESC1 other{};
            check(card->GetDesc1(&other));
            if (other.AdapterLuid.HighPart==d.AdapterLuid.HighPart &&
                other.AdapterLuid.LowPart==d.AdapterLuid.LowPart) seen=true;
        }
        if (!seen) cards.push_back(adapter);
    }
    if (cards.empty()) throw runtime_error("No DXGI hardware adapter");
    vector<Case> cases{{957,483,Scene::Still},{1920,1080,Scene::Move},{2560,1440,Scene::Move},
                       {3840,2160,Scene::Move},{3840,2160,Scene::Cut}};
    if (smoke) cases={{957,483,Scene::Still},{957,483,Scene::Move},{957,483,Scene::Cut}};
    int errors=0;
#ifdef FX_PRECISE_TEST
    int differences=0;
#else
    int frames=0, batches=0;
    Diagnosis diag;
#endif
    for (size_t card=0;card<cards.size();++card) {
        poll();
        auto adapter=cards[card].Get();
        wstring name=describe(adapter);
        line(L"\nGPU "+to_wstring(card+1)+L" / "+to_wstring(cards.size())+L"   "+name);
#ifdef FX_PRECISE_TEST
        PreciseTest probe;
#else
        if (!diagnostic) line(L"场景  档位  倍率     P50 A/B  变化     P95 A/B  变化     合成 P50 A/B");
        int prior=diag.issues();
#endif
        wstring task=L"创建 D3D11 设备";
        try {
            ComPtr<ID3D11Device> dev;
            ComPtr<ID3D11DeviceContext> ctx;
            D3D_FEATURE_LEVEL level=D3D_FEATURE_LEVEL_11_0;
            check(D3D11CreateDevice(adapter,D3D_DRIVER_TYPE_UNKNOWN,nullptr,
                D3D11_CREATE_DEVICE_BGRA_SUPPORT,&level,1,D3D11_SDK_VERSION,&dev,nullptr,&ctx));
            for (size_t ci=0;ci<cases.size();++ci) {
                Case c=cases[ci];
                task=c.label();
                Batch batch(*this,c,dev.Get(),ctx.Get(),engines);
                for (UINT fast:{0u,1u}) {
                    task=c.label()+(fast ? L" 性能" : L" 标准");
                    auto update=[&](wstring detail,double fraction) {
                        auto part=(double(ci)+(fast+fraction)*.5)/double(cases.size());
                        status(L"GPU "+to_wstring(card+1)+L"   "+task+L"   "+detail,
                               int(1000*(double(card)+part)/double(cards.size())));
                    };
                    update(L"校验画面",0);
                    batch.setup(fast!=0);
#ifdef FX_PRECISE_TEST
                    line(task);
                    probe.test(batch,fast!=0,smoke,update);
#else
                    if (diagnostic) {
                        const int checked=diag.checked, different=diag.different;
                        line(task);
                        for (UINT n=2;n<=6;++n) {
                            update(L"校验 X"+to_wstring(n),double(n-2)/6);
                            diag.inspect(batch,n,nullptr);
                        }
                        FxRtPhases times{5,{.03f,.19f,.38f,.71f,.91f}};
                        update(L"校验自定义时刻",5./6.);
                        diag.inspect(batch,6,&times);
                        line(L"  首轮 "+to_wstring(diag.checked-checked)+L" 张，A/B 不一致 "+
                             to_wstring(diag.different-different)+L" 张");
                        continue;
                    }
                    int before=batch.verified;
                    for (UINT n=2;n<=6;++n) batch.verify(n);
                    FxRtPhases times{5,{.03f,.19f,.38f,.71f,.91f}};
                    batch.verify(6,&times);
                    frames+=batch.verified-before;
                    if (c.scene==Scene::Still) {
                        line(task+L"   20 张逐字节一致");
                        continue;
                    }
                    vector<UINT> rates = c.scene==Scene::Cut ? vector<UINT>{4,6} : vector<UINT>{3,4,5,6};
                    vector<Timing> samples[7][2];
                    mt19937 rng(810);
                    int count=smoke ? 2 : rounds, pre=smoke ? 1 : warmup;
                    for (int i=-pre;i<count;++i) {
                        update(i<0 ? L"预热" : L"第 "+to_wstring(i+1)+L" / "+to_wstring(count)+L" 轮",
                               double(i+pre)/(count+pre));
                        shuffle(rates.begin(),rates.end(),rng);
                        for (UINT n:rates) for (int j=0;j<2;++j) {
                            int k=(i+pre+j)%2;
                            auto t=batch.run(k,n);
                            if (i>=0) { samples[n][k].push_back(t); ++batches; }
                        }
                    }
                    sort(rates.begin(),rates.end());
                    for (auto n:rates)
                        line(task+L" X"+to_wstring(n)+L"   "+score(samples[n][0],samples[n][1]));
#endif
                }
                ctx->ClearState();
                ctx->Flush();
            }
#ifdef FX_PRECISE_TEST
            line(L"GPU "+to_wstring(card+1)+L" 总计  "+probe.summary());
            differences+=probe.hasDifferences();
#else
            line(L"GPU "+to_wstring(card+1)+(diag.issues()!=prior ? L" 检出差异，未通过严格校验" :
                 L" 通过，全部输出逐字节一致"));
#endif
        } catch (const exception& e) {
            ++errors;
            line(task+L" 失败，停止此显卡测试。"+wide(e.what()));
        }
    }
    auto sec=chrono::duration_cast<chrono::seconds>(Clock::now()-start).count();
#ifdef FX_PRECISE_TEST
    line(L"完成 | 检出差异的显卡 "+to_wstring(differences)+L" | 设备错误 "+to_wstring(errors)+L" | 用时 "+to_wstring(sec)+L" 秒");
    return errors ? 1 : differences ? 3 : 0;
#else
    if (diagnostic) {
        line(L"\n首轮对照 "+to_wstring(diag.checked)+L" 张，A/B 差异 "+to_wstring(diag.different)+
             L" 张。复测波动 "+to_wstring(diag.variable)+L" 组，单槽对照差异 "+to_wstring(diag.solo)+
             L" 张，基线检查异常 "+to_wstring(diag.invalid)+L" 组。");
        line(L"设备执行错误 "+to_wstring(errors)+L"  |  用时 "+to_wstring(sec)+L" 秒");
        return errors ? 1 : diag.issues() ? 3 : 0;
    }
    line(L"\n"+wstring(errors?L"部分或全部失败":L"全部通过")+L" | 显卡 "+to_wstring(cards.size())+
         L" | 失败 "+to_wstring(errors)+L" | 已通过画面 "+to_wstring(frames)+
         L" | 计时批次 "+to_wstring(batches)+L" | 用时 "+to_wstring(sec)+L" 秒");
    return errors ? 1 : 0;
#endif
}
