// Compare the v1 pair, the constrained pair, and both changes against the same reference.
struct PreciseTest {
    struct Comparison {
        int left, right;
        const wchar_t* label;
        int frames=0;
        uint64_t pixels=0;
    };
    Comparison pairs[5]={{0,1,L"A/B"},{2,3,L"C/D"},{0,2,L"A/C"},{0,3,L"A/D"},{1,3,L"B/D"}};
    int checked=0, unstable=0, single=0;
    bool hasDifferences() const {
        for (auto& p:pairs) if (p.frames) return true;
        return unstable || single;
    }
    wstring summary() const {
        wostringstream out;
        out<<checked<<L" 张，差异张数/像素数";
        for (auto& p:pairs) out<<L"  "<<p.label<<L"="<<p.frames<<L"/"<<p.pixels;
        out<<L"  复测波动 "<<unstable<<L" 组，A 整批偏离单槽 "<<single<<L" 张";
        return out.str();
    }
    void inspect(Batch& b, UINT n, const FxRtPhases* times) {
        const UINT count=n-1, w=b.c.w;
        const wstring label=times?L"自定义":L"X"+to_wstring(n);
        const bool target=!times && n==3 && b.c.scene==Scene::Move && (w==1920 || w==957);
        vector<Pixels> images[4];
        for (int k=0;k<4;++k) {
            if (k) for (UINT i=0;i<count;++i) Diagnosis::clear(b,i);
            b.run(k,n,times);
            for (UINT i=0;i<count;++i) images[k].push_back(Diagnosis::read(b,i));
        }
        if (n==2) {
            bool same=true;
            for (UINT y=0;y<b.c.h && same;++y) for (UINT x=0;x<w;++x)
                if (images[0][0][y*w+x]!=pixel(x,y,b.c,0)) { same=false; break; }
            if (same != (b.c.scene!=Scene::Move)) throw runtime_error("Unexpected midpoint/endpoint match");
        }
        bool repeat=target;
        for (UINT i=0;i<count;++i) {
            ++checked;
            const auto tag=L"  "+label+L" slot="+to_wstring(i)+L" ";
            bool changed=false;
            for (auto& p:pairs) {
                auto& x=images[p.left][i];
                auto& y=images[p.right][i];
                if (x==y) continue;
                changed=true;
                fxdiag::Diff d(x,y,w);
                ++p.frames;
                p.pixels+=d.pixels;
                b.job.line(tag+p.label+L" "+d.describe(x,y,w));
            }
            if (!changed && !target) continue;
            repeat=true;
            if (times || n==2) continue;
            // The original single-output shader is unchanged across all four engines.
            Diagnosis::clear(b,i);
            b.run(0,n,nullptr,1u<<i);
            auto ref=Diagnosis::read(b,i);
            if (ref!=images[0][i]) ++single;
            wstring line=tag+L"与原版单槽不同的像素 A/B/C/D=";
            for (int k=0;k<4;++k)
                line+=(k?L"/":L"")+to_wstring(fxdiag::Diff(ref,images[k][i],w).pixels);
            b.job.line(line);
        }
        if (!repeat) return;
        int changes[4]{};
        for (int r=1;r<=4;++r) for (int j=0;j<4;++j) {
            int k=(r+j)%4;
            for (UINT i=0;i<count;++i) Diagnosis::clear(b,i,r>2);
            b.run(k,n,times);
            bool drift=false;
            for (UINT i=0;i<count;++i)
                if (images[k][i]!=Diagnosis::read(b,i)) drift=true;
            changes[k]+=drift;
        }
        if (changes[0] || changes[1] || changes[2] || changes[3]) ++unstable;
        b.job.line(L"  "+label+L" 追加 4 轮，偏离首轮批数 A/B/C/D="+to_wstring(changes[0])+L"/"+
                   to_wstring(changes[1])+L"/"+to_wstring(changes[2])+L"/"+to_wstring(changes[3]));
    }
    template<class Update> void test(Batch& b, bool fast, bool smoke, Update update) {
        PreciseTest scene;
        const bool timed=!fast && b.c.scene==Scene::Move;
        const double share=timed?.5:1.;
        FxRtPhases times{5,{.03f,.19f,.38f,.71f,.91f}};
        for (UINT n=2;n<=7;++n) {
            update(n==7?L"自定义":L"校验 X"+to_wstring(n),share*(n-2)/6);
            if (n==7) scene.inspect(b,6,&times);
            else scene.inspect(b,n,nullptr);
        }
        checked+=scene.checked;
        unstable+=scene.unstable;
        single+=scene.single;
        for (size_t i=0;i<size(pairs);++i) {
            pairs[i].frames+=scene.pairs[i].frames;
            pairs[i].pixels+=scene.pairs[i].pixels;
        }
        b.job.line(L"  "+scene.summary());
        if (!timed) return;
        b.job.line(L"  GPU 整批 P50 变化    整批 P95 变化    合成 P50（有差异时仅供排查）");
        const int pre=smoke?1:warmup, count=smoke?4:rounds;
        for (UINT n:{3u,6u}) {
            vector<Timing> samples[4];
            for (int r=-pre;r<count;++r) {
                update(L"计时 X"+to_wstring(n),.5+(n==6?.25:0)+.25*(r+pre)/(count+pre));
                for (int j=0;j<4;++j) {
                    int k=(j+r+pre)%4;
                    auto t=b.run(k,n);
                    if (r>=0) samples[k].push_back(t);
                }
            }
            for (auto& p:pairs)
                b.job.line(L"  X"+to_wstring(n)+L" "+p.label+L"  "+score(samples[p.left],samples[p.right]));
        }
    }
};
