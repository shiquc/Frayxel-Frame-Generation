#include "runner.h"
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <mutex>
#include <thread>
#include <stdexcept>
#include <vector>

#pragma comment(linker, "/manifestdependency:\"type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' processorArchitecture='*' publicKeyToken='6595b64144ccf1df' language='*'\"")

using namespace std;
namespace fs=std::filesystem;

namespace {
Run job;
mutex guard;
wstring text, detail=L"正在检测显卡…";
fs::path report;
int progress=0;
bool done=false;
int result=1;
HANDLE file=INVALID_HANDLE_VALUE;
HWND title, info, bar, output, copyBtn, openBtn, closeBtn;
HFONT normal, heading;
thread worker;

bool createReport(fs::path parent) {
    SYSTEMTIME t{};
    GetLocalTime(&t);
    wchar_t name[100]{};
    swprintf_s(name,L"%ls-%04d%02d%02d-%02d%02d%02d-%lu.txt",
               Run::prefix,t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,GetCurrentProcessId());
    auto path=parent/name;
    file=CreateFileW(path.c_str(),GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (file==INVALID_HANDLE_VALUE) return false;
    report=path;
    return true;
}
void append(wstring line) {
    line+=L"\r\n";
    for (size_t i=0;i<line.size();++i)
        if (line[i]==L'\n' && (i==0 || line[i-1]!=L'\r')) line.insert(i++,1,L'\r');
    lock_guard<mutex> lock(guard);
    bool first=text.empty();
    text+=line;
    if (file!=INVALID_HANDLE_VALUE) {
        if (first) line.insert(0,1,0xfeff);
        int n=WideCharToMultiByte(CP_UTF8,0,line.data(),int(line.size()),nullptr,0,nullptr,nullptr);
        string bytes(n,'\0');
        WideCharToMultiByte(CP_UTF8,0,line.data(),int(line.size()),bytes.data(),n,nullptr,nullptr);
        DWORD written=0;
        if (!WriteFile(file,bytes.data(),DWORD(n),&written,nullptr) || written!=DWORD(n)) {
            CloseHandle(file);
            file=INVALID_HANDLE_VALUE;
            report.clear();
        }
    }
}
void start(bool smoke) {
    int code=1;
    try {
        vector<wchar_t> path(32768);
        DWORD n=GetModuleFileNameW(nullptr,path.data(),DWORD(path.size()));
        if (!n || n>=path.size()) throw runtime_error("EXE path unavailable");
        job.dir=fs::path(path.data()).parent_path();
        if (!createReport(job.dir)) {
            error_code ec;
            auto tmp=fs::temp_directory_path(ec);
            if (!ec) createReport(tmp);
        }
        job.line=append;
        job.status=[](wstring label,int value) {
            lock_guard<mutex> lock(guard);
            detail=move(label);
            progress=value;
        };
        code=job.execute(smoke);
    } catch (const Cancelled&) {
        append(L"用户已停止，以上为部分结果。");
        code=2;
    } catch (const exception& e) {
        string s=e.what();
        append(L"测试失败，请确认已完整解压并保留 engine 文件夹。 "+wstring(s.begin(),s.end()));
    }
    lock_guard<mutex> lock(guard);
    if (file!=INVALID_HANDLE_VALUE) {
        if (!FlushFileBuffers(file)) report.clear();
        CloseHandle(file);
        file=INVALID_HANDLE_VALUE;
    }
    if (report.empty()) {
        detail=L"无法写入文件，请复制下方文本。";
        if (!code) code=1;
    } else {
        detail=(code==0 ? L"测试完成   " : code==2 ? L"已停止   " :
                code==3 ? L"诊断完成，发现差异   " : L"测试有报错   ")+report.wstring();
    }
    result=code;
    progress=1000;
    done=true;
}

bool copyText(HWND hwnd) {
    lock_guard<mutex> lock(guard);
    if (!OpenClipboard(hwnd)) return false;
    bool ok=false;
    auto bytes=(text.size()+1)*sizeof(wchar_t);
    HGLOBAL mem=GlobalAlloc(GMEM_MOVEABLE,bytes);
    if (auto data=GlobalLock(mem)) {
        memcpy(data,text.c_str(),bytes);
        GlobalUnlock(mem);
        ok=EmptyClipboard() && SetClipboardData(CF_UNICODETEXT,mem);
    }
    if (!ok && mem) GlobalFree(mem);
    CloseClipboard();
    return ok;
}
HWND child(HWND hwnd, LPCWSTR type,LPCWSTR label,DWORD flags,int id=0) {
    HWND ctrl=CreateWindowExW(0,type,label,WS_CHILD|WS_VISIBLE|flags,0,0,0,0,hwnd,
                              reinterpret_cast<HMENU>(INT_PTR(id)),GetModuleHandleW(nullptr),nullptr);
    SendMessageW(ctrl,WM_SETFONT,WPARAM(normal),TRUE);
    return ctrl;
}
LRESULT CALLBACK window(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp) {
    static bool finished=false;
    static size_t length=0;
    switch (msg) {
    case WM_CREATE:
        normal=CreateFontW(-16,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
        heading=CreateFontW(-23,0,0,0,FW_SEMIBOLD,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
        title=child(hwnd,L"STATIC",Run::caption,SS_LEFT);
        SendMessageW(title,WM_SETFONT,WPARAM(heading),TRUE);
        info=child(hwnd,L"STATIC",L"正在启动…",SS_LEFT|SS_PATHELLIPSIS|SS_NOPREFIX);
        bar=child(hwnd,PROGRESS_CLASSW,L"",PBS_SMOOTH);
        SendMessageW(bar,PBM_SETRANGE32,0,1000);
        output=child(hwnd,L"EDIT",L"",WS_BORDER|WS_VSCROLL|WS_HSCROLL|ES_READONLY|ES_MULTILINE|ES_AUTOHSCROLL);
        copyBtn=child(hwnd,L"BUTTON",L"复制全部结果",BS_DEFPUSHBUTTON,101);
        openBtn=child(hwnd,L"BUTTON",L"打开文本文件",BS_PUSHBUTTON,102);
        closeBtn=child(hwnd,L"BUTTON",L"停止测试",BS_PUSHBUTTON,103);
        EnableWindow(copyBtn,FALSE);
        EnableWindow(openBtn,FALSE);
        SetTimer(hwnd,1,160,nullptr);
        return 0;
    case WM_GETMINMAXINFO:
        reinterpret_cast<MINMAXINFO*>(lp)->ptMinTrackSize={560,400};
        return 0;
    case WM_SIZE: {
        int w=LOWORD(lp),h=HIWORD(lp);
        MoveWindow(title,20,14,w-40,36,TRUE);
        MoveWindow(info,20,56,w-40,26,TRUE);
        MoveWindow(bar,20,87,w-40,10,TRUE);
        MoveWindow(output,20,111,w-40,h-185,TRUE);
        MoveWindow(copyBtn,20,h-56,145,38,TRUE);
        MoveWindow(openBtn,175,h-56,145,38,TRUE);
        MoveWindow(closeBtn,w-142,h-56,122,38,TRUE);
        return 0;
    }
    case WM_TIMER: {
        lock_guard<mutex> lock(guard);
        if (done || !job.stop) SetWindowTextW(info,detail.c_str());
        SendMessageW(bar,PBM_SETPOS,progress,0);
        if (text.size()!=length) {
            SetWindowTextW(output,text.c_str());
            SendMessageW(output,EM_LINESCROLL,0,10000);
            length=text.size();
        }
        if (done) {
            finished=true;
            KillTimer(hwnd,1);
            EnableWindow(copyBtn,TRUE);
            EnableWindow(openBtn,!report.empty());
            EnableWindow(closeBtn,TRUE);
            SetWindowTextW(closeBtn,L"关闭");
        }
        return 0;
    }
    case WM_COMMAND:
        if (LOWORD(wp)==101 && finished)
            SetWindowTextW(copyBtn,copyText(hwnd)?L"已复制全部结果":L"复制失败，请重试");
        if (LOWORD(wp)==102 && finished && !report.empty())
            ShellExecuteW(hwnd,L"open",report.c_str(),nullptr,nullptr,SW_SHOWNORMAL);
        if (LOWORD(wp)==103) SendMessageW(hwnd,WM_CLOSE,0,0);
        return 0;
    case WM_CLOSE:
        if (finished) DestroyWindow(hwnd);
        else {
            job.stop=true;
            SetWindowTextW(info,L"正在停止并保存已有结果…");
            EnableWindow(closeBtn,FALSE);
        }
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd,msg,wp,lp);
}
}

int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,LPWSTR args,int show) {
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
    job.preview=!wcscmp(args,L"--preview");
    if (!wcscmp(args,L"--batch") || !wcscmp(args,L"--smoke") || job.preview) {
        start(!wcscmp(args,L"--smoke"));
        return result;
    }
    INITCOMMONCONTROLSEX cc{sizeof(cc),ICC_PROGRESS_CLASS};
    InitCommonControlsEx(&cc);
    WNDCLASSW wc{};
    wc.hInstance=instance;
    wc.hbrBackground=GetSysColorBrush(COLOR_BTNFACE);
    wc.hCursor=LoadCursorW(nullptr,IDC_ARROW);
    wc.lpfnWndProc=window;
    wc.lpszClassName=L"FrayxelBenchWindow";
    if (!RegisterClassW(&wc)) return 1;
    HWND hwnd=CreateWindowW(wc.lpszClassName,Run::caption,WS_OVERLAPPEDWINDOW,
                            CW_USEDEFAULT,CW_USEDEFAULT,960,650,nullptr,nullptr,instance,nullptr);
    if (!hwnd) return 1;
    ShowWindow(hwnd,show);
    worker=thread(start,false);
    MSG msg{};
    while (GetMessageW(&msg,nullptr,0,0)>0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    job.stop=true;
    worker.join();
    DeleteObject(normal);
    DeleteObject(heading);
    return result;
}
