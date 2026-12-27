"""Swap only the six-level, full resolution SDR coarse pass in an external test DLL."""
from pathlib import Path
import sys
from unittest.mock import patch
from experiments.coarse_keep import build as harness

HOOK = r"""
extern "C" FX_API int fxSwapCompose(FxContext* c, const wchar_t* file) {
    try {
        if (!c || c->color || c->bundle != &fxshader::standard) return -1;
        auto code = fxshader::compile("#define FX_PAN_SUPPORT 5u\n#define FX_AUTO_CUT 1\n" +
                        fxshader::readSource(file),fxshader::WideMotion,true);
        check(c->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
              nullptr, c->wideCoarse.ReleaseAndGetAddressOf()), "coarse probe");
        return 0;
    } catch(const std::exception& e) {
        lastError = e.what();
        return -3;
    }
}
"""

if __name__=='__main__':
    with patch.object(harness,'HOOK',HOOK):
        harness.build(*(Path(a).resolve() for a in sys.argv[1:]))
