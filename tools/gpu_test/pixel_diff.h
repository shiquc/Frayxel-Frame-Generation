#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fxdiag {
using Image = std::vector<unsigned>;
static_assert(sizeof(unsigned)==4);

struct Diff {
    unsigned total=0, pixels=0, rgb=0, overOne=0, first=0, left=0, top=0, right=0, bottom=0;
    std::array<unsigned,4> peak{}, channels{};
    std::array<uint64_t,4> sum{};
    static unsigned channel(unsigned p,unsigned k) { return (p>>(8*k))&255; }
    static std::wstring rgba(unsigned p) {
        std::wostringstream out;
        for(unsigned k=0;k<4;++k) out<<(k?L",":L"")<<channel(p,k);
        return out.str();
    }
    Diff(const Image& a,const Image& b,unsigned width) {
        if(!width || a.empty() || a.size()!=b.size() || a.size()%width || a.size()>UINT32_MAX)
            throw std::invalid_argument("Invalid RGBA8 comparison");
        total=unsigned(a.size());
        for(unsigned i=0;i<total;++i) {
            if(a[i]==b[i]) continue;
            const unsigned x=i%width, y=i/width;
            if(!pixels) { first=i; left=right=x; top=bottom=y; }
            ++pixels;
            left=std::min(x,left); top=std::min(y,top);
            right=std::max(x,right); bottom=std::max(y,bottom);
            unsigned largest=0;
            for(unsigned k=0;k<4;++k) {
                unsigned v=channel(a[i],k), w=channel(b[i],k);
                unsigned delta=v>w?v-w:w-v;
                peak[k]=std::max(peak[k],delta);
                sum[k]+=delta;
                channels[k]+=delta!=0;
                if(k<3) largest=std::max(largest,delta);
            }
            rgb+=largest!=0;
            overOne+=largest>1;
        }
    }
    std::wstring describe(const Image& a,const Image& b,unsigned width) const {
        if(!pixels) return L"一致";
        std::wostringstream s;
        s<<L"差异 "<<pixels<<L"/"<<total<<L" ("<<std::fixed<<std::setprecision(6)
         <<100.*pixels/total<<L"%)  RGB="<<rgb<<L"  RGB>1="<<overOne<<L"  Alpha="<<channels[3]
         <<L"  最大RGBA=";
        for(unsigned k=0;k<4;++k) s<<(k?L"/":L"")<<peak[k];
        s<<std::setprecision(9)<<L"  全图平均绝对误差RGBA=";
        for(unsigned k=0;k<4;++k) s<<(k?L"/":L"")<<double(sum[k])/total;
        s<<L"  RGB均误差="<<double(sum[0]+sum[1]+sum[2])/(3.*total)
         <<L"  首处("<<first%width<<L","<<first/width<<L") "
         <<rgba(a[first])<<L" → "<<rgba(b[first])
         <<L"  范围("<<left<<L","<<top<<L")-("<<right<<L","<<bottom<<L")";
        return s.str();
    }
};
}
