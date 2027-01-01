"""Procedural scenes. Render opaque layers via invertible maps in material coordinates.
Label endpoint flow at the FXFG 4x4 grid centers. Third and fourth channels per
direction give visibility and whether the point is near a motion boundary.
No input media or fonts required."""
import numpy as np,cv2,sys,math,json
from pathlib import Path
from multiprocessing import Pool
def save(dst,frames,fps,start,step):
    dst.mkdir(exist_ok=True,parents=True)
    h,w=frames[0].shape[:2]
    (dst/'scene.json').write_text(json.dumps(dict(width=w,height=h,phases=step-1,pairs=(len(frames)-1)//step,source_fps=fps,start=start)))
    with (dst/'frames.rgb').open('wb') as f:
        for x in frames:f.write(x.tobytes())

cv2.setNumThreads(1)
def scene(args):
    split,k,seed,root=args
    rng=np.random.default_rng(seed)
    u=rng.uniform; ri=rng.integers
    W,H=[(384,224),(512,288),(640,360),(768,432),(960,540)][k%5]
    extra=split in ('layers','reserve','blind')
    cinema=split in ['cinema','unseen'] or extra
    if cinema:
        W,H=[(704,396),(896,504),(1280,720),(960,544)][k%4]
    s=W/640; family=k%11
    # Cartoons, camera pans, zooms, rotational and non-rigid motion.
    cartoon=family in [1,3,6,9]; axis=family in (7,8)
    def col():return tuple(map(int,ri(8,244,size=3)))
    if cinema:
        family=[0,1,3,4,5,6,9,10,2][k%9];axis=False
        cartoon=family in [1,3,6,9]
    if extra:
        family=[1,6,3,10,2,9,4,0,5,1,10,3][k%12]
        cartoon=family in (1,3,6,9)
        W,H=[(576,320),(800,448),(960,544),(704,384),(1024,576)][k%5]
        if split=='blind':W,H=[(672,384),(848,480),(1136,640)][(k//5)%3]
        s=W/640
    def texture(bg):
        if axis and bg:
            tex=np.zeros((H,W,3),np.uint8)
            for i in range(ri(10,105)):
                x=ri(W); width=ri(1,max(3,W//26))
                tex[:,x:x+width]=col()
            if family==8:tex=cv2.resize(tex.transpose(1,0,2),(W,H))
            return tex
        z=np.zeros((H,W,3),np.float32)+col()
        if cinema:
            z*=u(.32,.91)
            z+=np.linspace(-35,35,H,dtype='f')[:,None,None]

        if not cartoon:
            for scale,g in [(48,35),(14,21),(6,14),(2,7)]:
                z+=cv2.resize(rng.normal(0,g,(H//scale,W//scale,3)).astype('f'),(W,H),interpolation=cv2.INTER_CUBIC)
        z=np.clip(z,0,255).astype('uint8')
        for i in range(60 if bg else 15):
            x,y=ri(W),ri(H); dx,dy=ri(1,W//6),ri(1,H//6)
            if i%3==0:cv2.line(z,(x,y),(x+dx,y-dy),col(),int(ri(1,5)),cv2.LINE_AA)
            elif i%3==1:cv2.rectangle(z,(x,y),(x+dx,y+dy),col(),-1)
            else:cv2.ellipse(z,(x,y),(dx,dy),u(0,180),0,360,col(),-1)
        if bg and family in [2,4]:
            step=int(ri(5,25)); shade=col()
            for j in range(0,W,step): cv2.line(z,(j,0),(j+int(step/3),H),shade,max(1,step//3))
        if cinema:
            gain=u(.27,.95)
            z=cv2.convertScaleAbs(z,alpha=gain,beta=u(0,32))
        if extra:
            # A low contrast palette with narrow high-contrast contours.
            if cartoon or k%4==1:
                m=rng.uniform(.1,.55)
                tint=ri(15,195,size=(1,1,3))
                z=(z*m+tint*(1-m)).astype('uint8')
            if bg and family in (10,2,5):
                for j in range(ri(5,35)):
                    p=int(ri(W))
                    cv2.line(z,(p,0),(p+int(ri(-10,11)),H-1),col(),int(ri(1,4)),cv2.LINE_AA)
        return z
    motion=u(.3,1.3) if family!=0 else .12
    if cinema:motion=u(.14,.86) if family!=0 else .035
    if extra:motion=u(.05,1.55) if k%3 else u(.03,.32)
    cam=u(-1,1,2)*[40,24]*s*motion
    if family==5:cam*=3.3
    if family in [1,4,6] and k%2==0:cam*=0
    if axis:cam[1 if family==7 else 0]=0
    layers=[]
    for i in range(1 if axis else int(ri(3,8))):
        bg=i==0
        center=np.array([W,H])*(.5 if bg else u(.09,.91,2))
        tex=texture(bg)
        mask=np.full((H,W),255 if bg else 0,'uint8')
        if not bg:
            x,y=W//2,H//2
            r=int(u(.06,.29)*H)
            kind=(i+family)%5
            if kind==0:
                cv2.rectangle(mask,(x-r*2,y-r//2),(x+r*2,y+r//2),255,-1)
                cv2.rectangle(mask,(x-r,y-r),(x+r,y),255,-1)
                for side in [-1,1]:cv2.circle(mask,(x+side*r,y+r//2),max(r//3,2),255,-1)
            elif kind==1:
                cv2.ellipse(mask,(x,y-r//2),(r//2,r//2),0,0,360,255,-1)
                cv2.fillPoly(mask,[np.int32([[x-r//3,y-r//3],[x+r//3,y-r//3],[x+r,y+r],[x-r//2,y+r]])],255)
                for j in range(ri(4,26)):
                    pts=np.array([(x+int(r*(t+u(-.1,.1))),y-r//2+int((.44*math.sin(4*t+j*.14)+t*.4)*r)) for t in np.linspace(.1,u(.7,2),10)],np.int32)
                    cv2.polylines(mask,[pts],False,255,int(ri(1,4)))
            elif kind==2:
                for j in range(ri(2,15)):
                    a=ri(-r,r);cv2.line(mask,(x-r,y+a),(x+r,y+ri(-r,r)),255,int(ri(1,5)))
            else:
                angle=np.arange(18)*np.pi/9
                pts=np.stack([x+np.cos(angle)*r*u(.4,1.3,18),y+np.sin(angle)*r*u(.5,1.2,18)],1)
                cv2.fillPoly(mask,[pts.astype('int32')],255)
            if cartoon: cv2.drawContours(tex,cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(15,14,25),int(ri(1,4)))
        d=cam if bg else cam+motion*s*u(-1,1,2)*[92,48]
        rot=0 if axis or (bg and family!=10) else u(-.33,.33)*motion
        zoom=u(-.36,.52) if axis or family==10 else u(-.12,.16)*motion
        bend=0 if bg or family not in [1,3,6,9] else u(-14,14)*s
        if extra:
            # Near-far parallax, translating occluders, and fine strands.
            if not bg:
                d=d*(.7+1.2*i/6)
                if cartoon:
                    for strand in range(ri(2,12)):
                        shift=ri(-r,r)
                        pts=[(x+int(t*2*r),y+int(shift+.25*r*np.sin(t*4+.4*strand))) for t in np.linspace(0,1,21)]
                        cv2.polylines(mask,[np.int32(pts)],False,255,int(ri(1,4)))
                        cv2.polylines(tex,[np.int32(pts)],False,col(),int(ri(1,4)),cv2.LINE_AA)
                if (k+i)%7==0:
                    for x0 in range(0,W,31):mask[:,x0:x0+6]=0
            if family==10:zoom=u(-.46,.56)
        layers.append((center,d,rot,zoom,bend,tex,mask))
    Y,X=np.mgrid[0:H,0:W].astype('f')+.5
    def tr(l,t):
        c,d,a,z,b,_,_=l
        if extra:
            # Non-linear intermediate trajectories with fixed endpoint poses.
            t=t+(.25-t*t)*(.38*math.sin(1.77*k+float(c[0])))
        scale=np.exp(z*t)
        return *(c+d*t).astype('f'),np.float32(np.cos(t*a)*scale),np.float32(np.sin(t*a)*scale),np.float32(t*b)
    def material(l,t,x,y):
        cx,cy,r,a,b=tr(l,t)
        dx,dy=x-cx,y-cy
        v=(dy*r-dx*a)/(r*r+a*a); m=(dx*r+dy*a)/(r*r+a*a)
        if b:m-=b*np.sin(v/(23*s))
        return m,v
    def screen(l,t,m,v):
        cx,cy,r,a,b=tr(l,t)
        if b:m=m+b*np.sin(v/(23*s))
        return cx+r*m-a*v,cy+a*m+r*v
    def render(t):
        ids=np.zeros((H,W),'uint8')
        for idx,l in enumerate(layers):
            m,v=material(l,t,X,Y); xx=m+W/2-.5; yy=v+H/2-.5
            img=cv2.remap(l[-2],xx,yy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
            if idx==0: out=img;continue
            alpha=cv2.remap(l[-1],xx,yy,cv2.INTER_LINEAR)
            ids[alpha>127]=idx
            cv2.copyTo(img,cv2.compare(alpha,255,cv2.CMP_EQ),out)
            sel=(alpha>0)&(alpha<255);f=alpha[sel,None].astype('f')/255
            out[sel]=img[sel]*f+out[sel]*(1-f)
        if not axis and k%3==1:out=np.clip(out.astype('f')*(1+.06*t)+rng.normal(0,2,(H,W,1)).astype('f'),0,255).astype('uint8')
        return out,ids
    A,I=render(-.5);M,_=render(0);B,J=render(.5)
    if cinema:
        # Observation model only. The geometric labels refer to center exposure.
        kernel=int(ri(1,7))*2+1
        if cartoon:kernel=3
        K=np.zeros((kernel,kernel),'f')
        angle=u(0,np.pi);r=kernel//2
        mx,my=int(r*np.cos(angle)),int(r*np.sin(angle))
        cv2.line(K,(r-mx,r-my),(r+mx,r+my),1,1)
        K/=K.sum()
        quality=int(ri(63,96))
        def obs(f):
            x=cv2.filter2D(f,-1,K)
            ok,encoded=cv2.imencode('.jpg',x,[1,quality])
            return cv2.imdecode(encoded,1)
        A,M,B=map(obs,[A,M,B])
        if extra and k%5==2:
            gain=u(-.18,.18)
            for t,f in [(-1,A),(1,B)]:
                f[:]=np.clip(f.astype('f')*(1+t*gain),0,255)
        if extra and split=='blind':
            for f in [A,M,B]:
                noise=rng.normal(0,1.25,(H,W,1)).astype('f')
                f[:]=np.clip(f.astype('f')+noise,0,255)
    def label(t,S,T):
        y,x=np.mgrid[2:H:4,2:W:4].astype('f')
        ids=S[2::4,2::4]
        fx=x.copy();fy=y.copy()
        for idx,l in enumerate(layers):
            j=ids==idx
            fx[j],fy[j]=screen(l,-t,*material(l,t,x[j],y[j]))
        seen=(cv2.remap(T,fx-.5,fy-.5,cv2.INTER_NEAREST,borderValue=255)==ids)
        border=cv2.morphologyEx(S,cv2.MORPH_GRADIENT,np.ones((11,11),'uint8'))[2::4,2::4]>0
        return np.stack([fx-x,fy-y,seen,border],2)
    folder=Path(root)/split/f's{seed}'
    save(folder,[A,M,B],24,0,2)
    np.stack([label(-.5,I,J),label(.5,J,I)]).astype('float16').tofile(folder/'truth.f16')
    (folder/'meta.json').write_text(json.dumps(dict(family=family,seed=seed)))
    return seed
if __name__=='__main__':
    splits=[('train',1800,1100000),('valid',240,2100000),('test',360,3100000),('hard',900,4100000),('cinema',1600,5100000),('unseen',320,6100000),('layers',1800,7100000),('reserve',300,8100000),('blind',480,9100000)]
    jobs=[(split,k,base+k,sys.argv[1]) for split,n,base in splits if split in sys.argv[2:] for k in range(n)]
    with Pool(5) as pool:
        for i,seed in enumerate(pool.imap_unordered(scene,jobs)):
            if i%100==0:print(i,seed,flush=True)
