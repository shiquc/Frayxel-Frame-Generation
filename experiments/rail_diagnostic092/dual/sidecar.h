// Included inside the private copy of FxContext.
ComPtr<ID3D11ComputeShader> dualPass;
Texture dual;
UINT dualW=0,dualH=0;
void buildAlternate(UINT w,UINT h){
    const UINT cols=(w+15)/16,rows=(h+15)/16;
    if(cols!=dualW || rows!=dualH){
        dual=Texture(device.Get(),cols,rows,DXGI_FORMAT_R16G16B16A16_FLOAT,readWrite);
        dualW=cols; dualH=rows;
    }
    // estimateFlow leaves the original pair bound at t0 and t1.
    run(dualPass.Get(),{w,h,0,0,{}},cols,rows,nullptr,nullptr,0,dual.uav.Get());
    ctx->CSSetShaderResources(6,1,dual.srv.GetAddressOf());
}
