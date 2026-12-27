"""Read the half-resolution luminance plane at the handoff back to stock search."""
from experiments.texture_pyramid.control import *
from experiments.texture_pyramid import build as harness
from unittest.mock import patch

READ=r"""
extern "C" FX_API int fxHalfPlane(FxContext* c,void* dst,size_t bytes) {
    try {
        if (!c || !c->frames || c->frames->levels.size()<2 || !dst) return -1;
        auto& plane=c->frames->levels[1];
        if (size_t(plane.width)*plane.height*4!=bytes) return -2;
        Texture staging(c->device.Get(),plane.width,plane.height,DXGI_FORMAT_R16G16_FLOAT,0);
        c->ctx->CopyResource(staging.resource.Get(), plane.luma.resource.Get());
        Readback data(c->ctx.Get(),staging.resource.Get());
        copyFrame(data.mapped,static_cast<uint8_t*>(dst),plane.height,size_t(plane.width)*4);
        return 0;
    } catch(...) { return -3; }
}
"""

def trace(work,release):
    directory=work/'trace'
    if not directory.exists():
        with patch.object(harness,'HOOK',harness.HOOK+READ):
            harness.build(directory,release)
    prior=load(work,'control')
    with (directory/'trace.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'kind seed dx dy card min_half max_half different_half zero2 zero1 zero0')
        for card in [1,0]:
            with methods(directory,card,['full']) as dev:
                g=dev['full']
                read=g.lib.fxHalfPlane
                read.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_size_t]
                for name,seed,dx,dy,s in cases():
                    u=pair(g,s[0],s[4],4)
                    roi=np.s_[144:-144,144:-144,:]
                    score=sum(round(cv.norm(r[roi],q[roi],cv.NORM_L2SQR)) for r,q in zip(s[1:4],u))
                    key=(name,seed,dx,dy,card)
                    r,=[r for r in prior if tuple(r[c] for c in 'kind seed dx dy card'.split())==tuple(map(str,key)) and r['method']=='full']
                    assert score==int(r['sse'])
                    half=np.empty((360,640,2),np.float16)
                    assert read(g.handle,half.ctypes.data,half.nbytes)==0
                    zeros=[]
                    for level in [2,1,0]:
                        v=flow_grid(g,s[0].shape,level)
                        margin=144//(4<<level)
                        zeros.append(round(100*np.mean(np.all(v[margin:-margin,margin:-margin].reshape(-1,2)==0,axis=1)),5))
                    log.writerow([*key,float(half.min()),float(half.max()),np.count_nonzero(half[:,:,0]!=half[:,:,1]),*zeros])

if __name__=='__main__':trace(Path(sys.argv[1]),Path(sys.argv[2]))
