"""External D3D11 test build. Only the standard full-size SDR path is exercised."""
from pathlib import Path
from unittest.mock import patch
import sys
from experiments.pan_luma import build as harness
from experiments.flow12.build import edit

HOOK=r"""
extern "C" FX_API int fxTextureTest(FxContext* c,const wchar_t* path) {
    try {
        if (!c || c->color || c->bundle!=&fxshader::standard || c->useHalf) return -1;
        const auto src="#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n"+fxshader::readSource(path);
        auto add=[&](fxshader::Pass pass,ComPtr<ID3D11ComputeShader>& dst) {
            auto code=fxshader::compile(src,pass,true);
            check(c->device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),
                  nullptr,dst.ReleaseAndGetAddressOf()),"feature pass");
        };
        add(fxshader::Shrink,c->texShrink);
        add(fxshader::Estimate,c->texEstimate);
        add(fxshader::Sparse,c->texSparse);
        add(fxshader::WideMotion,c->texWide);
        add(fxshader::Coarse,c->texCoarse);
        return 0;
    } catch(const std::exception& e) {
        lastError=e.what();
        return -2;
    }
}
"""
def inject(src):
    src=edit(src,'Texture luma, flow;', 'Texture luma, flow, detail;')
    src=edit(src,'bool pixelArt = false;', '''ComPtr<ID3D11ComputeShader> texShrink,texEstimate,texSparse,texWide,texCoarse;
    bool pixelArt = false;''')
    mark='            run(shader, settings, (level.width+7)/8,'
    src=edit(src,mark,'''            if (texShrink && i>=2) {
                if (!level.detail.resource)
                    level.detail=Texture(device.Get(),level.width,level.height,DXGI_FORMAT_R8G8_UNORM,readWrite);
                auto* input=i==2 ? full.luma.srv.Get() : frames->levels[i-1].detail.srv.Get();
                ctx->CSSetShaderResources(6,1,&input);
                ctx->CSSetUnorderedAccessViews(3,1,level.detail.uav.GetAddressOf(),nullptr);
                settings.passValue=UINT(i);
                shader=texShrink.Get();
            }
'''+mark)
    mark='            previous = level.luma.srv.Get();'
    src=edit(src,mark,'''            if (texShrink && i>=2) {
                ID3D11ShaderResourceView* clear=nullptr;
                ID3D11UnorderedAccessView* empty=nullptr;
                ctx->CSSetShaderResources(6,1,&clear);
                ctx->CSSetUnorderedAccessViews(3,1,&empty,nullptr);
            }
'''+mark)
    mark='            const UINT tile = firstFlow && bundle ? 16 : 32;'
    src=edit(src,mark,'''            if (it->detail.resource) {
                ctx->CSSetShaderResources(6,1,it->detail.srv.GetAddressOf());
                if (shader==wideCoarse.Get()) shader=texWide.Get();
                else if (shader==coarseFlow.Get()) shader=texCoarse.Get();
                else if (shader==estimate.Get()) shader=texEstimate.Get();
                else if (shader==sparse.Get()) shader=texSparse.Get();
                else throw std::runtime_error("Unsupported test level");
            }
'''+mark)
    mark='            coarse = it->flow.srv.Get();'
    return edit(src,mark,'''            if (it->detail.resource) {
                ID3D11ShaderResourceView* clear=nullptr;
                ctx->CSSetShaderResources(6,1,&clear);
            }
'''+mark)

def build(work,release):
    # Reuse the build recipe, without the older luminance experiment's edits.
    def replace(src,marker,value):
        return inject(src) if marker=='Texture luma, flow;' else src
    with patch.object(harness,'HOOK',HOOK),patch.object(harness,'edit',replace):
        harness.build(work.resolve(),release.resolve())
    assert 'fxTextureTest' in (work/'gpu.cpp').read_text(encoding='utf8')

if __name__=='__main__':build(*(Path(x) for x in sys.argv[1:]))
