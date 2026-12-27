"""Separate the contribution of the coarsest and quarter-size searches."""
from experiments.texture_pyramid.games import *
from experiments.texture_pyramid import build as original
from unittest.mock import patch

LEVELS={'light':60,'lower':28,'middle':24}
TRIAL=['base',*LEVELS]

def build(folder,release):
    old=original.inject
    def add(src):
        s=old(src)
        s=edit(s,'bool pixelArt = false;', 'unsigned layerMask=0;\n    bool pixelArt = false;')
        mark='            if (it->detail.resource) {'
        assert s.count(mark)==2
        return s.replace(mark,'            if (it->detail.resource && (layerMask & (1u << (&*it-frames->levels.data())))) {')
    hook=original.HOOK+'''
extern "C" FX_API void fxUseLayers(FxContext* c,unsigned mask) {
    c->layerMask=mask;
}
'''
    with patch.object(original,'inject',add),patch.object(original,'HOOK',hook):
        original.build(folder,release)

class Select:
    # Switch the mask before each interpolation, sharing weights, shaders and buffers.
    def __init__(self,g,mask):
        self.g,self.mask=g,mask
        self.apply=g.lib.fxUseLayers
        self.apply.argtypes=[ct.c_void_p,ct.c_uint]
        self.apply.restype=None
    @property
    def lib(self):
        self.apply(self.g.handle,self.mask)
        return self.g.lib
    def __getattr__(self,k):
        return getattr(self.g,k)

def run(work,release):
    out=work/'layers'
    if not (out/'probe.dll').exists():build(out,release)
    with ExitStack() as stack:
        dev={}
        for c in (1,0):
            gpu=stack.enter_context(methods(out,c,['base','light']))
            dev[c]={'base':gpu['base'],**{k:Select(gpu['light'],v) for k,v in LEVELS.items()}}
        games(out,dev)
        timing(out,dev,TRIAL)

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
