// Added to the private test translation unit only.
extern "C" FX_API int fxInstallCurve(FxContext* c, const wchar_t* file) {
    try {
        if (!c || c->color || c->bundle != &fxshader::standard) return -1;
        std::string src = "#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n"+fxshader::readSource(file);
        auto install=[&](fxshader::Pass pass, ComPtr<ID3D11ComputeShader>& shader) {
            auto code=fxshader::compile(src,pass,true);
            check(c->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
                  nullptr,shader.ReleaseAndGetAddressOf()),"curve probe");
        };
        install(fxshader::Estimate,c->estimate);
        install(fxshader::SingleTime,c->curveSingle);
        install(fxshader::Timed,c->curvePair);
        for(auto* t:{&c->stateNow,&c->stateOld})
            *t=Texture(c->device.Get(),1,1,DXGI_FORMAT_R32G32_FLOAT,readWrite);
        c->stateRead=Texture(c->device.Get(),1,1,DXGI_FORMAT_R32G32_FLOAT,0);
        return 0;
    } catch(const std::exception& e) { lastError=e.what();return -2; }
}
extern "C" FX_API int fxCurve(FxContext* c, float gain, UINT mode) {
    if(!c || !c->curveSingle || mode>2 || !(gain>=0 && gain<=1)) return -1;
    c->curveGain=gain;
    c->curveMode=mode;
    return 0;
}
extern "C" FX_API int fxState(FxContext* c, float* out) {
    try {
        if (!c || !c->stateNow.resource || !out) return -1;
        c->ctx->CopyResource(c->stateRead.resource.Get(),c->stateNow.resource.Get());
        Readback read(c->ctx.Get(),c->stateRead.resource.Get());
        std::memcpy(out,read.mapped.pData,8);
        return 0;
    } catch(const std::exception& e) { lastError=e.what();return -2; }
}
