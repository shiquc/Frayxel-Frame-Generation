"""Use a separate D3D11 probe that swaps only full resolution refinement."""
from experiments.coarse_keep import build as harness
from pathlib import Path
from unittest.mock import patch
import sys

HOOK=r"""
extern "C" FX_API int fxSwapFine(FxContext* c, const wchar_t* file) {
    try {
        if(!c || c->color || c->bundle!=&fxshader::standard) return -1;
        auto code=fxshader::compile("#define FX_AUTO_CUT 1\n"+fxshader::readSource(file),
                                    fxshader::Fine,true);
        check(c->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
                nullptr,c->refine.ReleaseAndGetAddressOf()),"swap fine");
        return 0;
    } catch(const std::exception& e) {lastError=e.what();return -3;}
}
"""
if __name__=='__main__':
    with patch.object(harness,'HOOK',HOOK):
        harness.build(*(Path(x).resolve() for x in sys.argv[1:]))
