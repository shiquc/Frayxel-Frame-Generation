"""Single-context SDR study. No network, presets or modifications to the production DLL."""
import csv
import ctypes as ct
import os
from pathlib import Path
import sys
import numpy as np
import cv2

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bench import cases, scene, out as original, D3D11, Timing
from overlay import rail
performance='--performance' in sys.argv
balanced='--balanced' in sys.argv
if performance and balanced:
    raise ValueError('Select one tier per process')
assets=original/'bands'
out=assets/'performance' if performance else assets/'balanced' if balanced else assets
out.mkdir(exist_ok=True)
os.environ['FRAYXEL_DLL']=str(assets/'probe/Release/film.dll')
MODES=(0,8,16,32,64,128,256)


class Bands(D3D11):
    def __init__(self,card):
        super().__init__(card,performance=performance,half_flow=performance)
        if not self.embedded_shaders:
            raise RuntimeError("Unexpected shader source")
        self.lib.filmMode.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_uint,ct.c_uint,ct.c_uint,ct.c_int]
        self.lib.bandRead.argtypes=[ct.c_void_p,ct.c_void_p]
        self.lib.filmRelease.restype=None
        print(self.adapter,flush=True)

    def close(self):
        if getattr(self,'handle',None):
            self.lib.filmRelease()
        super().close()

    def mode(self,a,m):
        h,w=a.shape[:2]
        if self.lib.filmMode(self.handle,str(assets),w,h,m,balanced):
            self._fail()

    def diag(self):
        values=np.zeros((9,2,4),dtype='float16')
        if self.lib.bandRead(self.handle,values.ctypes.data):
            self._fail()
        values[7:,0]=0
        if not np.isfinite(values).all():
            raise ValueError('Nonfinite result')
        return int(np.max(values[0,:,1])>.006), int(np.count_nonzero(values[1:,:,1]>.006))


def windows(suite):
    if suite=='fresh':
        # Different backgrounds from the first overlay set, shifted away from center.
        for i,(name,seq,_) in enumerate(cases('real')):
            if i%3!=1:
                continue
            j=i//3
            axis=(j//3)%2
            for cov in (15,30):
                h,w=seq[0].shape[:2]
                pitch=(9,12,18)[j%3]
                speed=(-14.25,8.75)[(j//6)%2]
                offset=(.26,.71)[j//12]
                u=np.arange(h if axis else w,dtype='f')[None,:]
                v=np.arange(w if axis else h,dtype='f')[:,None]
                band=abs(v/(w if axis else h)-offset)<cov/200
                f=[]
                for t,image in zip((-.5,0,.5),seq):
                    pos=u+.023*v-t*speed
                    k=np.round(pos/pitch)
                    dist=abs(pos-pitch*k+.14*pitch*np.cos(k*1.65))
                    a=np.clip(.12*pitch+.5-dist,0,1)*band
                    c=164+55*np.sin(k*1.9)+7*np.cos(v*.04)
                    if axis:
                        a,c=a.T,c.T
                    f.append((image*(1-a[...,None])+(a*c)[...,None]).astype('uint8'))
                    if t==0:
                        mask=(dist<.12*pitch+1.5)&band&(u>28)&(u<u.max()-28)
                        if axis:
                            mask=mask.T
                yield f'{cov}_{pitch}_{speed}_{axis}_{name}',f,mask
    elif suite=='overlay':
        for i,(name,seq,_) in enumerate(cases('real')):
            if i%3:
                continue
            j=i//3
            for cov in (20,50,85):
                pitch=(8,13,21)[j%3]
                speed=(7.5,15.5)[(j//3)%2]
                axis=(j//6)%2
                f,mask=rail(seq,pitch,speed,cov/100,axis)
                yield f'{cov}_{pitch}_{speed}_{axis}_{name}',f,mask
    elif suite=='angles':
        # Slopes are independent of direction. The bars move along x or y.
        for tilt in (.12,.26,.45):
            for pitch in (9,15,24):
                for speed in (-27.5,-12.75,6.25,22.5):
                    for axis in (0,1):
                        h,w=540,960
                        u,v=(np.arange(w)[None,:],np.arange(h)[:,None]) if not axis else (np.arange(h)[:,None],np.arange(w)[None,:])
                        rng=np.random.default_rng(int(50301+tilt*10000+pitch*100+speed*4+axis))
                        frames=[]
                        for t in (-.5,0,.5):
                            pos=u+tilt*v-t*speed
                            k=np.round(pos/pitch)
                            dist=abs(pos-k*pitch-.15*pitch*np.cos(1.4*k))
                            alpha=np.clip(.10*pitch+.5-dist,0,1)
                            bg=82+22*np.cos(.07*u+.025*v-.03*speed*t)
                            y=bg*(1-alpha)+(191+41*np.sin(k*1.75))*alpha+rng.normal(0,2.5,bg.shape)
                            if not t:
                                mask=(dist<.1*pitch+1.5)&(u>32)&(u<u.max()-32)
                            frames.append(np.clip(np.stack((y,.96*y,.85*y),-1),0,255).astype('uint8'))
                        if axis:
                            frames=[np.ascontiguousarray(f.transpose(1,0,2)) for f in frames]
                            mask=mask.T
                        yield f'{tilt}_{pitch}_{speed}_{axis}',frames,mask
    elif suite in ('hold','lines','real','transfer','six'):
        yield from cases(suite)
    else:
        raise ValueError(suite)


def quality(suite,card):
    with Bands(card) as p, (out/f'{suite}-{card}.csv').open('w',newline='') as file:
        writer=csv.writer(file)
        writer.writerow('name,mode,all,region,outside,global,bands,changed'.split(','))
        count=0
        modes=(0,128) if performance or balanced else (MODES if card==1 else (0,8,16,128))
        for name,seq,mask in windows(suite):
            n=len(seq)-1
            for m in modes:
                p.mode(seq[0],m)
                result=p.interpolate_batch(seq[0],seq[-1],n)
                g,b=p.diag()
                if not m:
                    base=result
                changed=not np.array_equal(base,result)
                if changed and not (g or b):
                    raise ValueError('Bypass mismatch')
                err=[cv2.absdiff(a,t) for a,t in zip(result,seq[1:-1])]
                full=np.mean([np.mean(cv2.mean(e)[:3]) for e in err])
                inside=outside=''
                if mask is not None:
                    inside=np.mean(cv2.mean(err[0],mask.astype('uint8'))[:3])
                    outside=np.mean(cv2.mean(err[0],(~mask).astype('uint8'))[:3])
                writer.writerow([name,m,full,inside,outside,g,b,int(changed)])
            count+=1
            if count%12==0:
                file.flush()
        if count!={'real':72,'six':72,'transfer':36,'overlay':72,'hold':180,'lines':72,'angles':72,'fresh':48}[suite]:
            raise RuntimeError(f'Missing inputs for {suite}')
        print(suite,count,flush=True)


if __name__=='__main__':
    for task in sys.argv[2:]:
        if task not in ('--performance','--balanced'):
            quality(task,int(sys.argv[1]))
