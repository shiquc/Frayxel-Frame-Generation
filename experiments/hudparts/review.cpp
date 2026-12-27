
// This fixture is appended to the native test helpers from the pinned revision.
extern "C" __declspec(dllimport) void selectTrial(const char *);

static void pattern(U *out, U width, U y, U id, U, bool) {
    for (U x=0; x<width; ++x) {
        U u = x + 11*id;
        U bg = ((u/9 * 37 + y/13 * 51) ^ (u/37 * 65)) & 255u;
        U value = 0xff000000u | (bg * 0x010101u);
        if (y%57<2 || (x%41<2 && y%57<31)) value = 0xff57c598u;
        out[x] = value;
    }
}

static void cutRow(U *out, U width, U, U id, U, bool) {
    std::fill_n(out, width, id==1 ? 0xff000000u : 0xffffffffu);
}

static void check(Test &t, U variant, const char *method) {
    selectTrial(method);
    t.start(variant);
    ok(fxSetEnhancedHudProtectionD3D12(t.stream,1),t.api);
    auto pair = [&](U n,U mask,decltype(&fillRow) row,const FxRtPhases *times=nullptr) {
        t.frame(0,1,n,0,FXRT_RESET_BEFORE,false,row);
        return t.frame(1,2,n,mask,0,false,row,times);
    };
    U masks=0, phases=0;
    for (U rate=2;rate<=6;++rate) {
        U full = (1u<<(rate-1))-1;
        auto expected = pair(rate,full,pattern);
        for (U mask=1;mask<=full;++mask) {
            Test::compare(pair(rate,mask,pattern),expected,mask);
            ++masks;
        }
        auto hard = pair(rate,full,cutRow);
        for (U i=0;i<rate-1;++i)
            require(hard[i]==Pixels(t.w*t.h,2*(i+1)<=rate ? 0xff000000u : 0xffffffffu),"cut error");
    }
    const auto bytes=t.api.imageBytes(t.stream);
    for (const auto &ph:phaseCases) {
        U mask=(1u<<ph.count)-1;
        auto all = pair(2,mask,pattern,&ph);
        auto endpoints = pair(2,mask,cutRow,&ph);
        for (U j=0;j<ph.count;++j) {
            FxRtPhases one{1,{ph.times[j]}};
            require(pair(2,1,pattern,&one)[0]==all[j],"phase grouping mismatch");
            require(endpoints[j]==Pixels(t.w*t.h,ph.times[j]<=0.5f ? 0xff000000u : 0xffffffffu),
                    "custom cut mismatch");
            ++phases;
        }
    }
    require(t.api.imageBytes(t.stream)==bytes,"unexpected memory growth");
    // Compare a continuous stream with reset pairs, including cancellation and history only.
    std::vector<Batch> ref(11);
    for (U i=2;i<=10;++i) {
        t.frame(0,i-1,6,0,FXRT_RESET_BEFORE,false,pattern);
        ref[i]=t.frame(i-1,i,6,31,0,false,pattern);
    }
    t.frame(0,1,6,0,FXRT_RESET_BEFORE,false,pattern);
    for (U i=2;i<=10;++i) {
        if (i==4) t.frame(i-1,i,6,31,0,true,pattern);
        auto current=t.frame(i-1,i,6,i==6 ? 0 : 31,0,false,pattern);
        if (i!=6) Test::compare(current,ref[i],31);
    }
    ok(fxSetEnhancedHudProtectionD3D12(t.stream,0),t.api);
    auto off=pair(6,31,pattern);
    ok(fxSetEnhancedHudProtectionD3D12(t.stream,1),t.api);
    Test::compare(pair(6,31,pattern),ref[2],31);
    require(off!=ref[2],"pattern did not exercise protection");
    std::cout << method << " variant=" << variant << " masks=" << masks
              << " phases=" << phases << " cut history toggle OK" << std::endl;
}

int main(int argc,char **argv) try {
    Test t;
    t.init(argc>1 ? std::stoul(argv[1]) : 1);
    t.resize(385,217,Host::rgba);
    for (auto variant : {FXRT_STANDARD,FXRT_BALANCED})
        for (const char *m : {"trim","lite"}) check(t,variant,m);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << std::endl;
    return 1;
}
