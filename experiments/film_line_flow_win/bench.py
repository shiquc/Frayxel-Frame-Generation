"""D3D11 SDR A/B probe. The original core and game cache are read-only."""
import csv
import ctypes as ct
import os
from pathlib import Path
import sys

import cv2
import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from frayxel.gpu import D3D11, Timing

out = root / 'build/film091'
os.environ['FRAYXEL_DLL'] = str(out/'probe/Release/film.dll')
cv2.setNumThreads(1)


class Probe(D3D11):
    def __init__(self, adapter):
        super().__init__(adapter)
        if not self.embedded_shaders:
            raise RuntimeError('Build matching embedded shaders first')
        self.lib.filmMode.argtypes = [ct.c_void_p, ct.c_wchar_p, ct.c_uint, ct.c_uint, ct.c_uint]
        self.lib.filmRead.argtypes = [ct.c_void_p, ct.c_void_p]
        self.lib.filmRelease.restype = None
        print(self.adapter, flush=True)

    def close(self):
        if getattr(self, 'handle', None):
            self.lib.filmRelease()
        super().close()

    def mode(self, shape, mode):
        h,w = shape[:2]
        if self.lib.filmMode(self.handle,str(out),w,h,mode):
            self._fail()

    def diag(self):
        v = np.zeros(12, np.float16)
        if self.lib.filmRead(self.handle, v.ctypes.data):
            self._fail()
        if not np.isfinite(v).all():
            raise ValueError('Non-finite diagnostics')
        return v.astype(float)


def scene(kind, pitch, speed, axis, seed, w=960, h=540):
    """Analytic subpixel line motion and textured backgrounds, no interpolation of the references."""
    rng=np.random.default_rng(seed)
    y,x=np.indices((h,w),dtype=np.float32)
    u,v=(x,y) if not axis else (y,x)
    a,b=(w,h) if not axis else (h,w)
    slope=0 if kind=='flat' else .035
    coord=u+slope*(v-b/2)
    noise=cv2.GaussianBlur(rng.normal(size=(h,w)).astype('f'),(7,7),1.4)
    frames=[]
    for t in (-.5,0,.5):
        d=coord-speed*t*(1+(.1*(v/b-.5) if kind=='depth' else 0))
        k=np.floor(d/pitch+.5)
        contrast=.78+.13*np.sin(k*2.71+.73*seed)
        jit=.12*pitch*np.sin(k*1.78) if kind!='flat' else 0
        dist=np.abs(d-k*pitch-jit)
        alpha=np.clip(pitch*.105+.5-dist,0,1)
        if kind=='depth':
            alpha*=((v>.14*b)&(v<.86*b))
        z=u-speed*t*(.3 if kind=='depth' else 1)
        bg=.32+.085*np.sin(.051*z+.04*v)+.055*np.cos(.179*z-.06*v)+.10*np.cos(.018*z-.01*v)
        shade=bg*(1-alpha)+contrast*alpha
        if kind=='depth':
            box=(np.abs(u-a*.41+speed*t)<a*.065)&(v>b*.26)&(v<b*.78)
            shade=np.where(box,.4+.1*np.sin(.2*v),shade)
        if t==0:
            mask=(dist<pitch*.105+1.5)&(u>28)&(u<a-28)&(v>20)&(v<b-20)
            if kind=='depth':
                mask&=(v>.14*b)&(v<.86*b)&~box
        shade=shade+noise*.018+rng.normal(0,.009,(h,w)).astype('f')
        frames.append(np.clip(255*np.stack([shade*.92,shade,shade*.87],axis=-1),0,255).astype('uint8'))
    return np.stack(frames),mask


def cases(suite):
    if suite=='hold':
        for kind in ('flat','tilted','depth'):
            for pitch in (7,10,13,19,25,35):
                for speed in (-17.25,-8.25,3.25,12.75,22.25):
                    for axis in (0,1):
                        seed=int(777000+pitch*1000+speed*20+axis)
                        frames,mask=scene(kind,pitch,speed,axis,seed)
                        yield f'{kind}_{pitch}_{speed}_{axis}',frames,mask
    elif suite=='lines':
        for kind in ('flat','tilted','depth'):
            for pitch in (8,16,32):
                for speed in (2.5,7.5,15.5,26.5):
                    for axis in (0,1):
                        seed=int(pitch*1000+speed*10+axis)
                        frames,mask=scene(kind,pitch,speed,axis,seed)
                        yield f'{kind}_{pitch}_{speed}_{axis}',frames,mask
    elif suite=='transfer':
        for f in sorted((root.parent/'.test-tmp/frayxel-transfer091/windows').glob('*.npy')):
            x=np.load(f,mmap_mode='r',allow_pickle=False)
            yield f.stem,x[2:5],None
    else:
        for f in sorted((root/'build/geometry091/frames').glob('*.npy')):
            a=np.load(f,mmap_mode='r',allow_pickle=False)
            n=3 if suite=='six' else 1
            k=len(a)//2
            yield f.stem,a[k-n:k+n+1],None


def quality(card,suite):
    with Probe(card) as p, (out/f'{suite}-{card}.csv').open('w',newline='') as file:
        writer=csv.writer(file)
        writer.writerow('name,n,mode,mae,region,gate,fast5,fast9,fast14,dx,cx,xx,xy,dy,cy,yx,yy'.split(','))
        for i,(name,seq,mask) in enumerate(cases(suite)):
            n=len(seq)-1
            baseline=None
            for m in ((0,2,4,7,8) if n>2 else (0,1,2,3,4,5,7,8)):
                p.mode(seq[0].shape,m)
                result=p.interpolate_batch(seq[0],seq[-1],n)
                info=p.diag()
                if not m:
                    baseline=result
                if m in (2,4,8) and not (info[0]>.0001 or max(info[5],info[9])>.006):
                    if not np.array_equal(result,baseline):
                        raise ValueError('Bypass differs from baseline')
                errs=[cv2.absdiff(y,x) for y,x in zip(result,seq[1:-1])]
                mae=np.mean([np.mean(cv2.mean(e)[:3]) for e in errs])
                region=errs[0][mask].mean() if mask is not None else ''
                writer.writerow([name,n,m,mae,region,*info])
            if i%12==0:
                print(i,name,flush=True)
                file.flush()
        print('done',suite,i+1,flush=True)


def timing(card, active=False):
    modes=[0,2,4,7,8]
    key='active' if active else 'time'
    with Probe(card) as p, (out/f'{key}-{card}.csv').open('w',newline='') as file:
        writer=csv.writer(file)
        writer.writerow('name,n,rep,mode,flow,fusion,gate,line'.split(','))
        for name,pitch,delta in (('slow',16,2.5),('medium',16,7.5),('fast',16,26.5)):
            if active and name=='fast':
                continue
            frames,_=scene('tilted',8 if active else pitch,delta,0,123,1920,1080)
            a,b=p._inputs(frames[0],frames[-1])
            for n in (2,6):
                dst=np.empty((n-1,1080,1920,4),'uint8')
                for rep in range(-4,20):
                    j=rep%len(modes)
                    order=modes[j:]+modes[:j]
                    if (rep//len(modes))%2:
                        order=order[::-1]
                    for m in order:
                        p.mode(a.shape,m)
                        t=Timing()
                        for attempt in range(5):
                            if p.lib.fxInterpolate(p.handle,1920,1080,a.ctypes.data,b.ctypes.data,n,
                                                   dst.ctypes.data,dst.nbytes,ct.byref(t)):
                                p._fail()
                            if min(t.flow_ms,t.fusion_ms)>0:
                                break
                        else:
                            raise ValueError('Invalid timestamp')
                        info=p.diag()
                        if rep>=0:
                            writer.writerow([name,n,rep,m,t.flow_ms,t.fusion_ms,info[0],max(info[5],info[9])])
                file.flush()
                print('timed',name,n,flush=True)


if __name__=='__main__':
    task=sys.argv[1]
    card=int(sys.argv[2])
    if task in ('time','active'):
        timing(card, task=='active')
    elif task in ('lines','real','six','transfer','hold'):
        quality(card,task)
    else:
        raise ValueError('Unknown suite')
