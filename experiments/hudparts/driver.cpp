
// Appended to the pinned native test fixture. Single-threaded test process.
extern "C" __declspec(dllimport) void selectTrial(const char *);
static const U *source;
static void row(U *out, U w, U y, U, U, bool) {
    std::memcpy(out, source + w*y, w*4);
}
struct Trial : Test { std::string name; };
extern "C" __declspec(dllexport) Trial *createTrial(U card, const char *name) try {
    auto test = std::make_unique<Trial>();
    test->name = name;
    selectTrial(name);
    test->init(card);
    ok(fxSetEnhancedHudProtectionD3D12(test->stream, test->name!="base"),test->api);
    return test.release();
} catch (const std::exception &e) { std::cerr<<e.what()<<std::endl; return nullptr; }

extern "C" __declspec(dllexport) void releaseTrial(Trial *t) { delete t; }

extern "C" __declspec(dllexport) int pairTrial(Trial *t,U w,U h,U n,const U *a,const U *b,U *out,double *ms) try {
    selectTrial(t->name.c_str());
    if (t->w!=w || t->h!=h) t->resize(w,h,Host::rgba);
    source = a;
    t->frame(0,1,n,0,FXRT_RESET_BEFORE,false,row);
    source = b;
    auto batch = t->frame(1,2,n,(1u<<(n-1))-1,0,false,row);
    for(U i=0;i<n-1;++i) std::memcpy(out+i*w*h,batch[i].data(),w*h*4);
    ms[0]=t->times[0]; ms[1]=t->times[1];
    return 0;
} catch (const std::exception &e) { std::cerr<<e.what()<<std::endl; return -1; }
