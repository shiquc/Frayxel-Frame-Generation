// Kept separate from the timed path. Read via the same staging texture as v1.
struct Diagnosis {
    int checked=0, different=0, variable=0, solo=0, invalid=0;
    int issues() const { return different+variable+solo+invalid; }
    static Pixels read(Batch& b, UINT slot) {
        b.job.poll();
        Pixels pixels(size_t(b.c.w)*b.c.h);
        b.ctx->CopyResource(b.staging.Get(),b.images[slot].Get());
        D3D11_MAPPED_SUBRESOURCE map{};
        check(b.ctx->Map(b.staging.Get(),0,D3D11_MAP_READ,0,&map));
        for (UINT y=0;y<b.c.h;++y)
            memcpy(pixels.data()+size_t(y)*b.c.w,static_cast<char*>(map.pData)+size_t(y)*map.RowPitch,b.c.w*4);
        b.ctx->Unmap(b.staging.Get(),0);
        return pixels;
    }
    static void clear(Batch& b, UINT i, bool mark=false) {
        const float value[]={mark?1.f:0.f,0,mark?1.f:0.f,0};
        b.ctx->ClearUnorderedAccessViewFloat(b.views[i].Get(),value);
    }
    void inspect(Batch& b, UINT n, const FxRtPhases* times) {
        const UINT count=n-1, w=b.c.w;
        const bool target=!times && n==3 && b.c.scene==Scene::Move && (w==1920 || w==957);
        wstring label=times?L"自定义":L"X"+to_wstring(n);
        auto log=[&](wstring msg){b.job.line(L"  "+label+L"  "+msg);};
        auto compare=[&](const wstring& tag, const Pixels& x, const Pixels& y, bool always=false) {
            fxdiag::Diff d(x,y,w);
            if (d.pixels || always) log(tag+L"  "+d.describe(x,y,w));
            return d.pixels!=0;
        };

        // Keep A, readback, transparent clear and B in the same order as the original test.
        b.run(0,n,times);
        vector<Pixels> a(count), v(count);
        for (UINT i=0;i<count;++i) {
            a[i]=read(b,i);
            clear(b,i);
        }
        b.run(1,n,times);
        bool mismatch=false;
        for (UINT i=0;i<count;++i) {
            v[i]=read(b,i);
            ++checked;
            if (compare(L"首轮 A/B slot="+to_wstring(i),a[i],v[i],target)) {
                ++different;
                mismatch=true;
            }
        }
        if (n==2) {
            bool same=true;
            for (UINT y=0;y<b.c.h && same;++y) for (UINT x=0;x<w;++x)
                if (a[0][y*w+x]!=pixel(x,y,b.c,0)) { same=false; break; }
            if (same != (b.c.scene!=Scene::Move)) {
                log(L"原版中点与输入的关系异常");
                ++invalid;
            }
        }
        if (!mismatch && !target) return;

        unsigned changed[2]{};
        // Alternate order. First two replays use transparent black and the
        // last two use transparent magenta to reveal unwritten color bytes.
        for (int r=1;r<=4;++r) for (int j=0;j<2;++j) {
            int k=(r+j)%2;
            for (UINT i=0;i<count;++i) clear(b,i,r>2);
            b.run(k,n,times);
            bool moved=false;
            for (UINT i=0;i<count;++i) {
                Pixels current=read(b,i);
                const auto& original=k?v[i]:a[i];
                if (current!=original) {
                    if (!changed[k] && !moved)
                        compare(wstring(k?L"B/B":L"A/A")+L" 第"+to_wstring(r+1)+L"轮 slot="+to_wstring(i),
                                original,current);
                    moved=true;
                }
            }
            changed[k]+=moved;
        }
        const bool drift=changed[0] || changed[1];
        variable+=drift;
        log(L"复测偏离各自首轮（批） A/A="+to_wstring(changed[0])+L"/4  B/B="+to_wstring(changed[1])+L"/4");
        if (drift) log(L"同版本重复输出有变化，需检查执行顺序、写入覆盖或运行环境。");
        else if (mismatch) log(L"两版各自稳定，A/B 差异重复出现。");
        if (times || n==2) return;
        for (UINT i=0;i<count;++i) {
            if (!target && a[i]==v[i]) continue;
            // Selecting just one slot avoids the paired shader while keeping the phase.
            auto single=[&](int k){
                clear(b,i);
                b.run(k,n,nullptr,1u<<i);
                return read(b,i);
            };
            auto sa=single(0), sb=single(1);
            wstring tag=L"slot="+to_wstring(i)+L" ";
            bool ab=compare(tag+L"单槽 A/B",sa,sb,true);
            bool da=compare(tag+L"A 整批/单槽",a[i],sa);
            bool db=compare(tag+L"B 整批/单槽",v[i],sb);
            if (da || db || ab) ++solo;
            if (!da && !db) log(tag+L"两版整批均与各自单槽一致");
            if (!drift && !ab && !da && db) log(tag+L"仅 B 整批与共同单槽结果不同，优先检查分块合成。");
        }
    }
};
