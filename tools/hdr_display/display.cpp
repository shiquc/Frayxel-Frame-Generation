#include "../common/runner.h"
#include "engine.h"
#include <algorithm>
#include <chrono>
#include <iomanip>

using namespace std;
const wchar_t* Run::prefix=L"Frayxel-HDR";
const wchar_t* Run::caption=L"Frayxel    HDR 显示测试  •  D3D11";

namespace {
using Clock=chrono::steady_clock;
constexpr auto hdrSpace=DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020;
constexpr auto linearSpace=DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709;
const wchar_t* yn(bool b) {return b?L"是":L"否";}
wstring errorText(const exception& e) {
    string s=e.what();
    return wstring(s.begin(),s.end());
}

struct Output {
    DXGI_OUTPUT_DESC desc{};
    bool hdr=false;
    bool uncertain=false;
    int paths=0;
    wstring info;

    explicit Output(IDXGIOutput* out) {
        check(out->GetDesc(&desc),"GetDesc");
        wostringstream text;
        text<<desc.DeviceName<<L"  ";
        auto r=desc.DesktopCoordinates;
        text<<r.right-r.left<<L"×"<<r.bottom-r.top;
        DEVMODEW mode{};
        mode.dmSize=sizeof(mode);
        if (EnumDisplaySettingsW(desc.DeviceName,ENUM_CURRENT_SETTINGS,&mode))
            text<<L"  "<<mode.dmDisplayFrequency<<L" Hz";
        ComPtr<IDXGIOutput6> ext;
        DXGI_OUTPUT_DESC1 d{};
        if (SUCCEEDED(out->QueryInterface(IID_PPV_ARGS(&ext))) && SUCCEEDED(ext->GetDesc1(&d))) {
            hdr=d.ColorSpace==hdrSpace;
            text<<L"  "<<d.BitsPerColor<<L" bpc  DXGI="<<int(d.ColorSpace)
                <<(hdr?L" (PQ / BT.2020)":L" (非 HDR 输出)");
            text<<L"\n  系统报告亮度 cd/m²，最低 "<<fixed<<setprecision(4)<<d.MinLuminance
                <<L"  峰值 "<<setprecision(1)<<d.MaxLuminance<<L"  全屏峰值 "<<d.MaxFullFrameLuminance;
        } else {
            uncertain=true;
            text<<L"  无法读取 DXGI 输出色彩空间";
        }
        UINT32 np=0,nm=0;
        if(GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS,&np,&nm)==ERROR_SUCCESS) {
            vector<DISPLAYCONFIG_PATH_INFO> pi(np);
            vector<DISPLAYCONFIG_MODE_INFO> mi(nm);
            if(QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS,&np,pi.data(),&nm,mi.data(),nullptr)==ERROR_SUCCESS)
            for(UINT j=0;j<np;++j) {
                const auto& src=pi[j].sourceInfo;
                const auto& target=pi[j].targetInfo;
                DISPLAYCONFIG_SOURCE_DEVICE_NAME sn{};
                sn.header={DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME,sizeof(sn),src.adapterId,src.id};
                if(DisplayConfigGetDeviceInfo(&sn.header) || _wcsicmp(sn.viewGdiDeviceName,desc.DeviceName)) continue;
                ++paths;
                DISPLAYCONFIG_TARGET_DEVICE_NAME tn{};
                tn.header={DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME,sizeof(tn),target.adapterId,target.id};
                if(!DisplayConfigGetDeviceInfo(&tn.header) && tn.monitorFriendlyDeviceName[0])
                    text<<L"\n  显示器 "<<tn.monitorFriendlyDeviceName;
                DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO_2 state{};
                state.header={DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO_2,sizeof(state),target.adapterId,target.id};
                if(!DisplayConfigGetDeviceInfo(&state.header)) {
                    bool active=state.activeColorMode==DISPLAYCONFIG_ADVANCED_COLOR_MODE_HDR;
                    text<<L"\n  HDR 支持 "<<yn(state.highDynamicRangeSupported)
                        <<L"  用户开启 "<<yn(state.highDynamicRangeUserEnabled)<<L"  当前生效 "<<yn(active);
                    if(active!=hdr) uncertain=true;
                } else {
                    DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO old{};
                    old.header={DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO,sizeof(old),target.adapterId,target.id};
                    if(!DisplayConfigGetDeviceInfo(&old.header))
                        text<<L"\n  旧版高级颜色支持 "<<yn(old.advancedColorSupported)
                            <<L"  启用 "<<yn(old.advancedColorEnabled)<<L"（HDR 状态以 DXGI 为准）";
                }
                DISPLAYCONFIG_SDR_WHITE_LEVEL white{};
                white.header={DISPLAYCONFIG_DEVICE_INFO_GET_SDR_WHITE_LEVEL,sizeof(white),target.adapterId,target.id};
                if(!DisplayConfigGetDeviceInfo(&white.header))
                    text<<L"\n  SDR 参考白 "<<white.SDRWhiteLevel*.08<<L" cd/m²";
            }
        }
        uncertain|=paths>1;
        info=text.str();
    }
};

struct Window {
    HWND hwnd=nullptr;
    int answer=0;
    static LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM w,LPARAM l) {
        auto self=reinterpret_cast<Window*>(GetWindowLongPtr(h,GWLP_USERDATA));
        if(msg==WM_CLOSE && self) { self->answer=5; return 0; }
        if(msg==WM_ERASEBKGND) return 1;
        if(msg==WM_LBUTTONDOWN && self) {
            RECT r{}; GetClientRect(h,&r);
            int x=LOWORD(l)*chartWidth/max(1L,r.right)-buttonStart;
            int y=HIWORD(l)*chartHeight/max(1L,r.bottom);
            if(y>=buttonsY && y<buttonsY+44 && x>=0 && x<5*buttonStep && x%buttonStep<buttonWidth)
                self->answer=x/buttonStep+1;
            return 0;
        }
        return DefWindowProcW(h,msg,w,l);
    }
    explicit Window(HMONITOR monitor) {
        WNDCLASSW c{};
        c.lpfnWndProc=proc; c.hInstance=GetModuleHandle(nullptr);
        c.hCursor=LoadCursor(nullptr,IDC_ARROW);
        c.lpszClassName=L"FX_HDR_chart_v1";
        if(!RegisterClassW(&c) && GetLastError()!=ERROR_CLASS_ALREADY_EXISTS)
            throw runtime_error("RegisterClass");
        MONITORINFO mi{sizeof(mi)};
        if(!GetMonitorInfoW(monitor,&mi)) throw runtime_error("GetMonitorInfo");
        RECT r=mi.rcWork;
        double scale=min({2.,.96*(r.right-r.left)/chartWidth,.96*(r.bottom-r.top)/chartHeight,
                          max(1.,(r.right-r.left)/1920.)});
        int width=int(chartWidth*scale),height=int(chartHeight*scale);
        hwnd=CreateWindowExW(WS_EX_TOPMOST|WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW,c.lpszClassName,
            L"Frayxel HDR",WS_POPUP,(r.left+r.right-width)/2,(r.top+r.bottom-height)/2,
            width,height,nullptr,nullptr,c.hInstance,nullptr);
        if(!hwnd) throw runtime_error("CreateWindow");
        SetWindowLongPtr(hwnd,GWLP_USERDATA,reinterpret_cast<LONG_PTR>(this));
    }
    ~Window() {DestroyWindow(hwnd);}
    void pump(Run& job) {
        job.poll();
        MSG msg;
        while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
};

bool present(Run& job,IDXGIFactory2* factory,const Output& screen,Engine& engine,const Chart& chart) {
    Window win(screen.desc.Monitor);
    DXGI_SWAP_CHAIN_DESC1 d{};
    d.Width=chartWidth; d.Height=chartHeight; d.Format=engine.format; d.SampleDesc.Count=1;
    d.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount=2;
    d.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD; d.Scaling=DXGI_SCALING_STRETCH;
    d.AlphaMode=DXGI_ALPHA_MODE_IGNORE;
    ComPtr<IDXGISwapChain1> chain;
    ComPtr<IDXGISwapChain3> sc;
    check(factory->CreateSwapChainForHwnd(engine.dev,win.hwnd,&d,nullptr,nullptr,&chain),"CreateSwapChainForHwnd");
    check(chain.As(&sc),"IDXGISwapChain3");
    check(factory->MakeWindowAssociation(win.hwnd,DXGI_MWA_NO_ALT_ENTER),"window association");
    auto verifyOutput=[&]() {
        ComPtr<IDXGIOutput> out;
        check(sc->GetContainingOutput(&out),"GetContainingOutput");
        Output current(out.Get());
        if(current.desc.Monitor!=screen.desc.Monitor || !factory->IsCurrent() ||
           (!job.preview && (!current.hdr || current.uncertain))) throw runtime_error("Display or color mode changed");
    };
    ShowWindow(win.hwnd,SW_SHOWNOACTIVATE);
    win.pump(job);
    verifyOutput();
    auto cs=engine.pq?hdrSpace:linearSpace;
    UINT flags=0;
    check(sc->CheckColorSpaceSupport(cs,&flags),"CheckColorSpaceSupport");
    if(!(flags&DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT))
        throw runtime_error("Swap chain does not support requested color space for presentation");
    check(sc->SetColorSpace1(cs),"SetColorSpace1");
    job.line(engine.pq?L"  RGB10A2 / PQ / BT.2020  交换链色彩空间设置成功":
                       L"  RGBA16F / 线性 scRGB  交换链色彩空间设置成功");
    ComPtr<ID3D11Texture2D> back;
    check(sc->GetBuffer(0,IID_PPV_ARGS(&back)),"GetBuffer");
    Bytes pixels;
    chart.draw(pixels,0);
    engine.submit(pixels,true);
    UINT submitted=0, observed=0,generated=0,first=0,last=0,seen=0;
    HRESULT statHr=S_OK;
    auto sample=[&]() {
        DXGI_FRAME_STATISTICS st{};
        statHr=sc->GetFrameStatistics(&st);
        if (statHr==S_OK && st.PresentCount>=first && st.PresentCount<=last &&
            st.PresentCount>seen && st.PresentRefreshCount) {
            seen=st.PresentCount;
            ++observed;
            if((seen-first)%2==0) ++generated;
        }
    };
    auto start=Clock::now();
    const auto limit=job.preview?chrono::seconds(3):chrono::seconds(10);
    for(unsigned i=1;Clock::now()-start<limit && !win.answer;++i) {
        chart.draw(pixels,i);
        engine.submit(pixels);
        for(int j=0;j<2;++j) {
            win.pump(job);
            engine.ctx->CopyResource(back.Get(),j?engine.input.Get():engine.mid.Get());
            check(sc->Present(1,0),"Present");
            check(sc->GetLastPresentCount(&last),"GetLastPresentCount");
            if(!submitted) first=last;
            if(last!=first+submitted) throw runtime_error("Discontinuous present ID");
            ++submitted;
            sample();
        }
        if(i%30==0 && !factory->IsCurrent()) throw runtime_error("Display change detected");
    }
    for(int i=0;i<60 && seen!=last;++i) {win.pump(job);Sleep(3);sample();}
    verifyOutput();
    wostringstream s;
    s<<L"  已提交 "<<submitted<<L" 帧，DXGI 观察到 "<<observed
     <<L" 帧（插帧 "<<generated<<L" / 原帧 "<<observed-generated<<L"）";
    if(statHr!=S_OK) s<<L" 统计状态 0x"<<hex<<unsigned(statHr);
    job.line(s.str());
    job.line(wstring(L"  肉眼观察：")+answers[win.answer]);
    return generated>0 && observed>generated;
}
}
int Run::execute(bool smoke) {
    SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    line(L"Frayxel HDR Test v1  |  v0.7.5 标准版 2×  |  D3D11 960×540");
    line(preview?L"开发预览，不计 HDR 显示结果。":smoke?L"仅离屏自检。":
         L"按屏幕检测。每种模式约 10 秒，可点击画面底部选项提前结束该项。");
    line(L"只记录显示和测试信息。标称亮度、系统报告均不等于面板实测。");
    line(L"未开启 HDR 时只做计算自检。测试不会更改显示设置。");
    const auto dll=dir/L"engine"/L"frayxel_gpu.dll";
    unique_ptr<remove_pointer_t<HMODULE>,decltype(&FreeLibrary)> module(
        LoadLibraryExW(dll.c_str(),nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32),FreeLibrary);
    if(!module) throw runtime_error("Cannot load engine/frayxel_gpu.dll");
    auto get=reinterpret_cast<FxRtGetApi11Fn>(GetProcAddress(module.get(),"fxGetRealtimeApiD3D11"));
    FxRtApi11 api{sizeof(api)};
    if(!get || get(FXRT_ABI_V2,&api)!=FXRT_OK || !api.create || !api.destroy || !api.submit ||
       !api.getCaps || !api.queryFormat || !api.lastError) throw runtime_error("SDK ABI mismatch");
    ComPtr<IDXGIFactory2> factory;
    check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)),"DXGI factory");
    struct Target { ComPtr<IDXGIAdapter1> adapter; ComPtr<IDXGIOutput> out; };
    vector<Target> targets;
    for(UINT i=0;;++i) {
        ComPtr<IDXGIAdapter1> a;
        auto hr=factory->EnumAdapters1(i,&a);
        if(hr==DXGI_ERROR_NOT_FOUND) break;
        check(hr,"EnumAdapters");
        DXGI_ADAPTER_DESC1 gpu{};
        check(a->GetDesc1(&gpu),"Adapter description");
        if(gpu.Flags&DXGI_ADAPTER_FLAG_SOFTWARE) continue;
        for(UINT j=0;;++j) {
            ComPtr<IDXGIOutput> out;
            hr=a->EnumOutputs(j,&out);
            if(hr==DXGI_ERROR_NOT_FOUND || hr==DXGI_ERROR_NOT_CURRENTLY_AVAILABLE) break;
            check(hr,"EnumOutputs");
            DXGI_OUTPUT_DESC od{};
            if(SUCCEEDED(out->GetDesc(&od)) && od.AttachedToDesktop && od.Monitor)
                targets.push_back({a,out});
        }
    }
    if(targets.empty()) throw runtime_error("No desktop output. Run on a local desktop.");
    int verified=0,shown=0,errors=0,skipped=0,unconfirmed=0;
    for(size_t i=0;i<targets.size();++i) {
        poll();
        auto& t=targets[i];
        const auto title=L"屏幕 "+to_wstring(i+1);
        try {
            Output screen(t.out.Get());
            line(L"\n"+title+L"  "+screen.info);
            DXGI_ADAPTER_DESC1 gpu{};
            check(t.adapter->GetDesc1(&gpu),"GPU");
            wostringstream name;
            name<<L"  "<<gpu.Description<<L"  PCI "<<hex<<gpu.VendorId<<L"-"<<gpu.DeviceId<<dec;
            LARGE_INTEGER v{};
            if(SUCCEEDED(t.adapter->CheckInterfaceSupport(__uuidof(IDXGIDevice),&v)))
                name<<L"  驱动 "<<HIWORD(v.HighPart)<<L"."<<LOWORD(v.HighPart)<<L"."<<HIWORD(v.LowPart)<<L"."<<LOWORD(v.LowPart);
            line(name.str());
            bool display=screen.hdr && !screen.uncertain && !smoke && !preview;
            if(!display && !preview) {
                ++skipped;
                line(smoke?L"  跳过显示：仅自检。":screen.uncertain?
                    L"  跳过显示：输出状态不明确，请使用扩展模式并保持显示设置不变。":
                    L"  跳过显示：当前没有 HDR 输出。请在 Windows 显示设置中选择此屏，确认支持并开启 HDR 后重跑。");
            }
            ComPtr<ID3D11Device> dev;
            ComPtr<ID3D11DeviceContext> ctx;
            D3D_FEATURE_LEVEL level=D3D_FEATURE_LEVEL_11_0;
            check(D3D11CreateDevice(t.adapter.Get(),D3D_DRIVER_TYPE_UNKNOWN,nullptr,
                D3D11_CREATE_DEVICE_BGRA_SUPPORT,&level,1,D3D11_SDK_VERSION,&dev,nullptr,&ctx),"D3D11CreateDevice");
            for(int j=0;j<2;++j) {
                poll();
                const wstring mode=j?L"HDR10 PQ":L"scRGB";
                int progress=int(1000*(i*2+j)/(targets.size()*2));
                status(title+L"  ·  "+mode+L"   正在校验像素",progress);
                line(L"  "+mode);
                bool computed=false;
                try {
                    Engine engine(api,dev.Get(),ctx.Get(),j!=0);
                    Chart chart(j!=0,preview,int(i)+1);
                    engine.verify(chart);
                    ++verified; computed=true;
                    line(j?L"  计算通过：静止图一致，PQ 512/592 → 559，运动中点有效。":
                           L"  计算通过：静止图一致，线性 4/8 → 6，运动中点有效。");
                    if(display || preview) {
                        status(title+L"  ·  "+mode+L"   请观察测试画面",progress);
                        bool ok=present(*this,factory.Get(),screen,engine,chart);
                        if(!ok) {
                            line(L"  呈现待确认：没有同时取得插帧和原帧的显示记录。");
                            ++unconfirmed;
                        } else if(display) {
                            ++shown;
                            line(L"  HDR 呈现已确认，画质需目测。");
                        } else line(L"  开发预览完成，未计入 HDR 呈现。");
                    }
                } catch(const exception& e) {
                    line(wstring(computed?L"  呈现失败：":L"  计算失败：")+errorText(e));
                    ++errors;
                }
                ctx->ClearState();
                ctx->Flush();
            }
        } catch(const exception& e) { line(title+L" 检测失败："+errorText(e)); ++errors; }
    }
    line(L"\n汇总  |  屏幕 "+to_wstring(targets.size())+L"  |  离屏计算通过 "+to_wstring(verified)+
        L" 项  |  HDR 呈现已确认 "+to_wstring(shown)+L" 项  |  跳过显示 "+to_wstring(skipped)+
        L" 屏  |  待确认 "+to_wstring(unconfirmed)+L" 项  |  错误 "+to_wstring(errors));
    if(!shown) line(L"本次未验证 HDR 屏幕呈现。");
    return errors||unconfirmed?1:0;
}
