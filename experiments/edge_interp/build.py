"""Only the standard SDR synthesis passes can be swapped in this probe."""
from pathlib import Path
import sys
from unittest.mock import patch
from experiments.coarse_keep import build as harness

HOOK = r"""
extern "C" FX_API int fxSwapCompose(FxContext* c,const wchar_t* file) {
    try {
        if (!c || c->color || c->bundle!=&fxshader::standard) return -1;
        auto src="#define FX_AUTO_CUT 1\n"+fxshader::readSource(file);
        for (auto pass : {fxshader::Flow,fxshader::Timed}) {
            auto blob=fxshader::compile(src,pass,true);
            auto& dst=pass==fxshader::Flow ? c->composeFlow : c->composeAt;
            check(c->device->CreateComputeShader(blob->GetBufferPointer(),blob->GetBufferSize(),
                     nullptr,dst.ReleaseAndGetAddressOf()),"swap composition");
        }
        return 0;
    } catch(const std::exception& e) {
        lastError=e.what();
        return -3;
    }
}
"""
if __name__=='__main__':
    with patch.object(harness,'HOOK',HOOK):
        harness.build(*(Path(a).resolve() for a in sys.argv[1:]))
