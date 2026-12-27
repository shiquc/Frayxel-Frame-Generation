"""Texture-only translations with known displacements. No wrapping or rotation."""
from experiments.texture_pyramid.probe import *

def cases():
    for seed in [29,83,102]:
        rng=np.random.default_rng(seed)
        y,x=np.ogrid[:960,:1600]
        amp=rng.integers(0,2,(60,100),dtype=np.uint8)
        amp=np.repeat(np.repeat(amp,16,axis=0),16,axis=1)
        # Alternating pairs are 0/255 or 85/170. Every aligned 2x2 averages to 127.5.
        for name,cell in [('checker',1),('blocks',2)]:
            img=(85*(1-amp)).astype(np.uint8)
            img=np.where(((x//cell+y//cell)%2)==0,img,255-img)
            if cell==1:assert np.all(img.reshape(480,2,800,2).sum((1,3))==510)
            bg=cv.cvtColor(img,cv.COLOR_GRAY2RGBA)
            for dx,dy in [(8,0),(12,4),(16,-8),(24,8),(-32,0),(13,5)]:
                yield name,seed,dx,dy,[bg[120-dy*j:840-dy*j,160-dx*j:1440-dx*j].copy() for j in range(-2,3)]

def test(work):
    with (work/'control.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'kind seed dx dy card method sse wrong0 wrong2 cut')
        for card in [1,0]:
            with methods(work,card,['base','raw','full']) as dev:
                for name,seed,dx,dy,s in cases():
                    for m,g in dev.items():
                        u=pair(g,s[0],s[4],4)
                        if m=='base':
                            ref=u
                            continue
                        if m=='raw':assert np.array_equal(u,ref)
                        roi=np.s_[144:-144,144:-144,:]
                        sse=sum(round(cv.norm(r[roi],q[roi],cv.NORM_L2SQR)) for r,q in zip(s[1:4],u))
                        rates=[]
                        for level in (0,2):
                            z=flow_grid(g,s[0].shape,level)
                            edge=144//(4<<level)
                            v=z[edge:-edge,edge:-edge]
                            err=(v-np.array([dx,dy,-dx,-dy])*4).reshape(-1,2)
                            rates.append(round(100*np.mean(np.linalg.norm(err,axis=1)>2),5))
                        log.writerow([name,seed,dx,dy,card,m,sse,*rates,int(z[0,0,0]>=16384)])

if __name__=='__main__':test(Path(sys.argv[1]))
