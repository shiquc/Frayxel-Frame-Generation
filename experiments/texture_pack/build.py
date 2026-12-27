"""Use the external probe build recipe. Change the resource layout only in the experiment."""
from experiments.texture_pyramid import build as previous
from experiments.flow12.build import edit
from unittest.mock import patch
from pathlib import Path
import sys

def inject(src):
    src=edit(src,'Texture luma, flow;', 'Texture luma, flow, packed;')
    src=edit(src,'bool pixelArt = false;', '''ComPtr<ID3D11ComputeShader> texShrink,texEstimate,texSparse;
    int packing=0;
    bool pixelArt = false;''')
    start='            run(shader, settings, (level.width+7)/8,'
    src=edit(src,start,'''            bool feature=packing && i>=2 && i<=4 && i+1<frames->levels.size();
            if (feature) {
                if (!level.packed.resource) {
                    auto fmt=packing==16 ? DXGI_FORMAT_R16G16B16A16_FLOAT :
                             packing==1 ? DXGI_FORMAT_R8G8_UNORM : DXGI_FORMAT_R8G8B8A8_UNORM;
                    level.packed=Texture(device.Get(),level.width,level.height,fmt,readWrite);
                }
                auto* input=i==2 ? full.luma.srv.Get() : frames->levels[i-1].packed.srv.Get();
                ctx->CSSetShaderResources(6,1,&input);
                ctx->CSSetUnorderedAccessViews(3,1,level.packed.uav.GetAddressOf(),nullptr);
                settings.passValue=UINT(i);
                shader=texShrink.Get();
            }
'''+start)
    mark='            previous = level.luma.srv.Get();'
    src=edit(src,mark,'''            if (feature) {
                ID3D11ShaderResourceView* clear=nullptr;
                ID3D11UnorderedAccessView* empty=nullptr;
                ctx->CSSetShaderResources(6,1,&clear);
                ctx->CSSetUnorderedAccessViews(3,1,&empty,nullptr);
            }
'''+mark)
    mark='            const UINT tile = firstFlow && bundle ? 16 : 32;'
    src=edit(src,mark,'''            if (it->packed.resource && packing!=2) {
                ctx->CSSetShaderResources(6,1,it->packed.srv.GetAddressOf());
                if (shader==estimate.Get()) shader=texEstimate.Get();
                else if (shader==sparse.Get()) shader=texSparse.Get();
                else throw std::runtime_error("Unsupported feature level");
            }
'''+mark)
    mark='            coarse = it->flow.srv.Get();'
    return edit(src,mark,'''            if (it->packed.resource && packing!=2) {
                ID3D11ShaderResourceView* clear=nullptr;
                ctx->CSSetShaderResources(6,1,&clear);
            }
'''+mark)

def build(work,release):
    hook=previous.HOOK.replace('fxTextureTest(FxContext* c,const wchar_t* path)','fxTextureTest(FxContext* c,const wchar_t* path,int format)')
    hook=edit(hook,'        add(fxshader::WideMotion,c->texWide);\n        add(fxshader::Coarse,c->texCoarse);',
              '        c->packing=format;')
    with patch.object(previous,'inject',inject),patch.object(previous,'HOOK',hook):
        previous.build(work,release)

if __name__=='__main__':build(*(Path(x) for x in sys.argv[1:]))
