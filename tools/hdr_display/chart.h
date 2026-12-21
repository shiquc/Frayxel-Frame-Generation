#pragma once
#include <windows.h>
#include <cstdint>
#include <vector>

constexpr int chartWidth=960, chartHeight=540, buttonsY=470;
constexpr int buttonStart=36, buttonStep=180, buttonWidth=168;
constexpr const wchar_t* answers[]={L"未评价",L"正常",L"过暗 / 偏灰",L"高光不分层",L"偏色 / 闪烁",L"跳过"};
using Bytes=std::vector<unsigned char>;

struct Chart {
    bool pq;
    Bytes image;
    unsigned stride() const { return chartWidth*(pq?4:8); }
    Chart(bool pq, bool preview, int screen);
    void draw(Bytes& target, unsigned frame) const;
};
