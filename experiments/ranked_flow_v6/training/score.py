import numpy as np,cv2,sys,csv,json
from pathlib import Path
from multiprocessing import Pool
cv2.setNumThreads(1)
def y(x):return cv2.cvtColor(x,cv2.COLOR_RGB2GRAY)
def grad(x):
    return cv2.magnitude(cv2.Sobel(x,cv2.CV_32F,1,0,scale=.25),cv2.Sobel(x,cv2.CV_32F,0,1,scale=.25))
def avg(a,mask):
    return float(cv2.mean(a,mask.astype('uint8'))[0]) if mask.any() else np.nan
def quality(ref,pred):
    a=y(ref);b=y(pred); e=cv2.absdiff(a,b)
    ga=grad(a);gb=grad(b)
    edge=ga>24
    d=cv2.absdiff(ref,pred);c=cv2.max(cv2.max(d[:,:,0],d[:,:,1]),d[:,:,2])
    gt=cv2.Canny(a,50,100);got=cv2.Canny(b,50,100)
    matchA=cv2.dilate(gt,None);matchB=cv2.dilate(got,None)
    unmatched=cv2.countNonZero(cv2.subtract(gt,matchB))+cv2.countNonZero(cv2.subtract(got,matchA))
    denom=cv2.countNonZero(gt)+cv2.countNonZero(got)
    return dict(mae=float(e.mean()),rgb=float(d.mean()),edge=avg(e,edge),gradient=float(cv2.absdiff(ga,gb).mean()),miss=100*unmatched/max(1,denom),bad40=100*float((c>40).mean()),sharp=float(gb.mean()),sharpGT=float(ga.mean())),cv2.subtract(b,a,dtype=cv2.CV_16S)
def proxy(a,b,v):
    h,w=v.shape[:2]
    gy,gx=np.mgrid[0:h,0:w].astype('f')
    vals=[]
    for A,B,V,U in [(a,b,v[:,:,:2],v[:,:,2:]),(b,a,v[:,:,2:],v[:,:,:2])]:
        p=gx*4+1.5;q=gy*4+1.5
        x=p+V[:,:,0];z=q+V[:,:,1]
        ca=cv2.remap(A,p,q,1);cb=cv2.remap(B,x,z,1,borderMode=1)
        cyc=cv2.remap(U,gx+V[:,:,0]/4,gy+V[:,:,1]/4,1,borderMode=1)+V
        vals.append([cv2.absdiff(ca,cb).mean(),np.linalg.norm(cyc,axis=2).mean(),np.linalg.norm(V,axis=2).mean()])
    return dict(zip(('warp','cycle','speed'),np.mean(vals,axis=0)))
def clip(args):
    src,dst=args
    cfg=json.loads((src/'scene.json').read_text()); w,h,n=map(cfg.get,('width','height','pairs'))
    x=np.memmap(src/'frames.rgb','uint8','r',shape=(n*2+1,h,w,3))
    out=np.memmap(dst/'output.rgb','uint8','r',shape=(n,h,w,3))
    v=np.memmap(dst/'vectors.rgba16f','float16','r',shape=(n,(h+3)//4,(w+3)//4,4)).astype('f')
    rows=[];last=None; synthetic=(src/'truth.f16').exists()
    for i in range(n):
        a,m,b=x[2*i:2*i+3]
        row=dict(name=src.name,pair=i,frame=cfg['start']+i*2+1,cut=int(v[i,0,0,0]>=16000),copy=int(np.array_equal(a,out[i]) or np.array_equal(b,out[i])),static=int(np.array_equal(a,b)))
        d,err=quality(m,out[i]);row.update(d)
        row['temp']=float(cv2.absdiff(err,last).mean()) if last is not None else np.nan; last=err
        if synthetic:
            row['family']=json.loads((src/'meta.json').read_text())['family']
            lab=np.fromfile(src/'truth.f16','e').astype('f').reshape(2,h//4,w//4,4)
            vec=np.stack(np.split(v[i],2,axis=2))
            epe=np.linalg.norm(lab[:,:,:,:2]-vec,axis=3)
            for label,mask in [('epe',lab[:,:,:,2]>0),('bound',(lab[:,:,:,2]*lab[:,:,:,3])>0),('hidden',lab[:,:,:,2]==0),('large',(lab[:,:,:,2]>0)&(np.linalg.norm(lab[:,:,:,:2],axis=3)>40))]:
                row[label]=float(epe[mask].sum(dtype='d')) if not row['cut'] else 0
                row[label+'N']=int(mask.sum()) if not row['cut'] else 0
        elif not row['cut']:row.update(proxy(a,b,v[i]))
        else: row.update(dict(warp=np.nan,cycle=np.nan,speed=np.nan))
        rows.append(row)
    return rows
def report(rows):
    for group in [*sorted(set(r['name'][0] for r in rows)), '*']:
        batch=[r for r in rows if group=='*' or r['name'].startswith(group)]
        keys=['mae','rgb','edge','gradient','miss','bad40','sharp','sharpGT','temp','warp','cycle','speed']
        stats={k:np.nanmean([float(r[k]) for r in batch]) for k in keys if k in batch[0] and any(np.isfinite(float(r[k])) for r in batch)}
        for k in ['epe','bound','hidden','large']:
            if k in batch[0]:stats[k]=sum(float(r[k]) for r in batch)/max(1,sum(int(r[k+'N']) for r in batch))
        print(group,len(batch),'copy',sum(int(r['copy'])-int(int(r['static']) and int(r['copy'])) for r in batch),'cut',sum(int(r['cut']) for r in batch),' '.join(f'{k}={v:.3f}' for k,v in stats.items()),flush=True)
if __name__=='__main__':
 if len(sys.argv)==2:
    report(list(csv.DictReader(open(sys.argv[1]))))
 else:
    src,dst=map(Path,sys.argv[1:3])
    with Pool(5) as pool:
        rows=sum(pool.map(clip,[(p,dst/p.name) for p in sorted(src.glob('*')) if (p/'frames.rgb').exists()]),[])
    with open(sys.argv[3],'w') as f:
        wr=csv.DictWriter(f,fieldnames=rows[0].keys());wr.writeheader();wr.writerows(rows)
    report(rows)
