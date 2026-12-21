#include "chart.h"
#include <DirectXPackedVector.h>
#include <algorithm>
#include <cmath>
#include <string>
#include <stdexcept>

namespace {
// Absolute light in linear Rec.709. Both outputs describe the same colors.
struct Light { double r,g,b; };
Light gray(double v) { return {v,v,v}; }
unsigned code(double value) {
    const auto y=std::pow(std::clamp(value/10000.,0.,1.),2610./16384.);
    return unsigned(std::lround(1023*std::pow((3424./4096.+2413./128.*y)/(1+2392./128.*y),2523./32.)));
}
void pixel(Bytes& dst, bool pq, int x, int y, Light c) {
    const size_t i=size_t(y)*chartWidth+x;
    if (pq) {
        unsigned r=code(.627404*c.r+.329283*c.g+.043313*c.b);
        unsigned g=code(.069097*c.r+.919540*c.g+.011363*c.b);
        unsigned b=code(.016391*c.r+.088013*c.g+.895596*c.b);
        unsigned packed=r|(g<<10)|(b<<20)|(3u<<30);
        memcpy(dst.data()+4*i,&packed,4);
    } else {
        using DirectX::PackedVector::XMConvertFloatToHalf;
        uint16_t packed[]={XMConvertFloatToHalf(float(c.r/80)),XMConvertFloatToHalf(float(c.g/80)),
                           XMConvertFloatToHalf(float(c.b/80)),0x3c00};
        memcpy(dst.data()+8*i,packed,8);
    }
}

// Render glyph coverage only. GDI never writes directly into the HDR surface.
struct Labels {
    HDC dc=CreateCompatibleDC(nullptr);
    HBITMAP dib=nullptr;
    unsigned* data=nullptr;
    HGDIOBJ original=nullptr;
    Labels() {
        BITMAPINFO info{};
        info.bmiHeader={sizeof(BITMAPINFOHEADER),chartWidth,-chartHeight,1,32,BI_RGB};
        dib=CreateDIBSection(dc,&info,DIB_RGB_COLORS,reinterpret_cast<void**>(&data),nullptr,0);
        if (!dc || !dib) {
            if (dc) DeleteDC(dc);
            if (dib) DeleteObject(dib);
            throw std::runtime_error("GDI label surface");
        }
        original=SelectObject(dc,dib);
        memset(data,0,chartWidth*chartHeight*4);
        SetBkMode(dc,TRANSPARENT);
        SetTextColor(dc,RGB(255,255,255));
    }
    ~Labels() { SelectObject(dc,original); DeleteObject(dib); DeleteDC(dc); }
    void text(int x,int y,int size,const std::wstring& s, int width=0) {
        HFONT font=CreateFontW(-size,0,0,0,size>=22?FW_SEMIBOLD:FW_NORMAL,0,0,0,DEFAULT_CHARSET,
            OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH,L"Microsoft YaHei UI");
        auto old=SelectObject(dc,font);
        RECT area{x,y,x+(width?width:chartWidth-x),y+size+10};
        DrawTextW(dc,s.c_str(),-1,&area,(width?DT_CENTER:DT_LEFT)|DT_SINGLELINE|DT_NOPREFIX);
        SelectObject(dc,old);
        DeleteObject(font);
    }
};
}

Chart::Chart(bool isPQ,bool preview,int screen):pq(isPQ),image(size_t(chartHeight)*stride()) {
    Labels labels;
    std::vector<Light> canvas(chartWidth*chartHeight,Light{.55,1.25,2.4});
    auto rect=[&](int x,int y,int width,int height,Light color) {
        for(int j=y;j<y+height;++j) std::fill_n(canvas.begin()+j*chartWidth+x,width,color);
    };
    const Light teal{3,52,47};
    rect(36,22,5,31,teal);
    labels.text(55,19,25,L"Frayxel    /    "+std::wstring(pq?L"HDR10  PQ":L"scRGB  FP16"));
    labels.text(523,25,17,preview?L"开发预览   /   不计入 HDR 显示结果":
        L"屏幕 "+std::to_wstring(screen)+L"    ·    "+(pq?L"02":L"01")+L" / 02    ·    2× 实时插帧");
    labels.text(36,75,17,L"灰阶与高光     /     标称亮度  cd/m²      ·      高亮区域可能由屏幕自动压缩");
    const int nits[]={0,1,5,20,80,100,203,400,600,1000};
    for (int i=0;i<10;++i) {
        const int x=36+i*89;
        rect(x,107,84,54,gray(nits[i]));
        labels.text(x,166,16,std::to_wstring(nits[i]),84);
    }
    for (int x=0;x<888;++x) rect(36+x,202,1,36,gray(203.*x/887));
    labels.text(36,249,16,L"看渐变是否平滑，灰色是否中性。两轮色块的颜色应大致一致。");
    const Light colors[]={{100,3,2},{100,42,1},{92,86,2},{4,80,18},{2,76,91},{5,24,100},{65,6,91},{80,80,80}};
    for(int i=0;i<8;++i) rect(36+i*111,283,106,34,colors[i]);
    for(int x=0;x<888;++x) rect(36+x,340,1,56,gray(x%74==0?8:2));
    labels.text(36,409,16,L"观察移动亮块有无明显闪烁或拖影。点选本轮观感，未选择将自动继续。");
    for(int i=0;i<5;++i) {
        int x=buttonStart+i*buttonStep;
        rect(x,buttonsY,buttonWidth,44,i==0?Light{1,16,14}:Light{3,6,10});
        labels.text(x,buttonsY+10,17,answers[i+1],buttonWidth);
    }
    GdiFlush();
    for(int y=0;y<chartHeight;++y) for(int x=0;x<chartWidth;++x) {
        auto c=canvas[y*chartWidth+x];
        double a=(labels.data[y*chartWidth+x]&255)/255.;
        pixel(image,pq,x,y,{c.r*(1-a)+a*112,c.g*(1-a)+a*117,c.b*(1-a)+a*122});
    }
}

void Chart::draw(Bytes& target,unsigned frame) const {
    target=image;
    int left=43+8*(102-std::abs(int(frame%204)-102));
    for(int y=0;y<40;++y) for(int x=0;x<56;++x) {
        auto v=(x<2 || y<2 || x>=54 || y>=38)?gray(400):
               (x/8+y/8)%2?Light{4,90,78}:Light{2,39,55};
        pixel(target,pq,left+x,348+y,v);
    }
}
