"""Read composition intermediates through an external SDR probe."""
from experiments.pan_luma import build as harness
from experiments.edge_interp.build import HOOK
from experiments.flow12.build import edit
from unittest.mock import patch
from pathlib import Path
import sys

def inject(src,mark,value):
    if mark=='bool pixelArt = false;':
        value='float diagnosticMode = 0;\n    '+value
        line='            const UINT gx = mirror ? 16 : 8, gy = mirror ? 4 : 8;'
        src=edit(src,line,'            settings.weights[2] = diagnosticMode;\n'+line)
    return edit(src,mark,value)

if __name__=='__main__':
    code=harness.HOOK+HOOK+'''
extern "C" FX_API void fxStage(FxContext* c,int mode) {
    c->diagnosticMode = float(mode);
}
'''
    with patch.object(harness,'HOOK',code),patch.object(harness,'edit',inject):
        harness.build(*(Path(s).resolve() for s in sys.argv[1:]))
