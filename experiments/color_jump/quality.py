import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from experiments.stroke.check import save,windows as swindows
from experiments.hudparts.compare081 import samples
from collections import defaultdict

def cases():
    for r,s in effects():
        yield 'effects',r['clip'],r['group'],int(r['start']),s,{r['group']:tuple(int(r[k]) for k in 'xywh')},'EXACT'
    for tag,k,n,s,boxes in swindows(T,'quick'):
        yield 'quick',tag,'Minecraft',k,s,boxes,'registered'
    for tag,k,n,s,boxes in samples(T,'high'):
        yield 'hud',tag,tag,k,s,boxes,'registered'
    for c,name,start,seq,lookup0 in mainset():
        for j,rates in [(0,(2,3,4,5,6)),(12,(4,6)),(24,(4,6))]:
            for n in rates:
                yield 'main',c,name,start+j,seq[j:j+n+1],{},lookup0

def peak4(im):
    b,g,r,_=cv.split(im)
    return cv.max(b,cv.max(g,r))
def score(s,old,new):
    n=len(s)-1
    z=np.zeros_like(s[0][:,:,0])
    changed=[z]+[peak4(cv.absdiff(u,v)) for u,v in zip(old,new)]+[z]
    for j,(o,u,gt) in enumerate(zip(old,new,s[1:-1]),1):
        e=changed[j]
        h,w=e.shape
        num=cv.countNonZero(e)
        ss=round(cv.norm(o,gt,cv.NORM_L2SQR))
        l1=round(cv.norm(o,gt,cv.NORM_L1))
        stats=[0]*12
        if num:
            y,x=np.nonzero(e)
            ao=o[y,x,:3].astype('i4')-gt[y,x,:3]
            au=u[y,x,:3].astype('i4')-gt[y,x,:3]
            po=np.abs(ao).max(1);pu=np.abs(au).max(1)
            ds=int((au**2-ao**2).sum());dl=int((np.abs(au)-np.abs(ao)).sum())
            interest=cv.dilate(cv.Canny(cv.cvtColor(gt,cv.COLOR_RGBA2GRAY),60,140),np.ones((5,5),np.uint8))[y,x]>0
            de=int((np.abs(au[interest])-np.abs(ao[interest])).sum())
            stats=[ds,dl,de,int((pu>32).sum()-(po>32).sum()),np.count_nonzero((po>32)&(pu<=16)),np.count_nonzero((pu>32)&(po<=16)),int((po>pu).sum()),int((po<pu).sum()),int((e[y,x]>8).sum()),int((e[y,x]>32).sum()),int((pu-po).min()),int((pu-po).max())]
        dt=0
        # Change in temporal L1 across consecutive signed reconstruction errors.
        for idx in ([j,j+1] if j==n-1 else [j]):
            mask=cv.max(changed[idx-1],changed[idx])
            if not cv.countNonZero(mask):continue
            y,x=np.nonzero(mask)
            def err(data,i):
                return 0 if i in (0,n) else data[i-1][y,x,:3].astype('i4')-s[i][y,x,:3]
            dt+=int((abs(err(new,idx)-err(new,idx-1))-abs(err(old,idx)-err(old,idx-1))).sum())
        yield [j,h*w,ss,l1,num,*stats,dt]

def quality():
    with ExitStack() as stack:
        ds={c:stack.enter_context(devices(c,['base','valid'],True)) for c in (1,0)}
        def table(name,fields):
            f=stack.enter_context((D/(name+'.csv')).open('x',newline='',encoding='utf8',buffering=1))
            log=csv.writer(f);log.writerow(fields.split());return log
        q=table('frames','idx group clip game start rate card slot pixels sse l1 changed dsse dl1 dedge dbad fix harm better worse d8 d32 mostBetter mostWorse dtemporal')
        roi=table('zones','idx card slot zone base_l1 valid_l1 changed')
        loc=table('crops','idx card slot name x y delta')
        manifest=table('plan','idx group clip game start rate width height check')
        cache={}
        results=read(D/'screen.csv')
        ref={(r['clip'],int(r['start']),int(r['n']),int(r['slot'])):r for r in results if r['version']=='valid'}
        tally=0
        for idx,(scope,c,name,k,s,boxes,mark) in enumerate(cases()):
            n=len(s)-1; h,w=s[0].shape[:2]
            manifest.writerow([idx,scope,c,name,k,n,w,h,mark])
            if idx%12==0:print(idx,scope,c,k,flush=True)
            for card,dev in ds.items():
                old,new=[render(g,s[0],s[-1],n) for g in dev.values()]
                for row in score(s,old,new):
                    j=row[0];o,u,gt=old[j-1],new[j-1],s[j]
                    key=c,k,n,j
                    if card==1 and key in ref and scope in ('main','effects'):
                        r=ref[key]
                        assert (int(r['refSSE']),int(r['SSE']))==(row[2],row[2]+row[5]),(key,r,row)
                        tally+=1
                    q.writerow([idx,scope,c,name,k,n,card,*row])
                    for tag,(x,y,bw,bh) in boxes.items():
                        p=np.s_[y:y+bh,x:x+bw]
                        roi.writerow([idx,card,j,tag,*[int(cv.norm(a[p],gt[p],cv.NORM_L1)) for a in (o,u)],cv.countNonZero(peak4(cv.absdiff(o[p],u[p])))])
                    if not row[4]:continue
                    delta=peak4(cv.absdiff(u,gt)).astype('f')-peak4(cv.absdiff(o,gt)).astype('f')
                    area=cv.boxFilter(delta,-1,(48,32),normalize=False,borderType=cv.BORDER_CONSTANT)
                    lo,hi,pt1,pt2=cv.minMaxLoc(area)
                    for desc,(x,y),value in [('win',pt1,-lo),('loss',pt2,hi)]:
                        tag=f'{scope}_{card}_{desc}'
                        if value<=cache.get(tag,0):continue
                        cache[tag]=value
                        x=max(0,min(x-64,w-128));y=max(0,min(y-48,h-96))
                        loc.writerow([idx,card,j,tag,x,y,value])
                        save(D,tag,[a[y:y+96,x:x+128] for a in (s[0],gt,o,u,s[-1])],2)
        print('screen matches',tally,flush=True)
        assert tally>=769
if __name__=='__main__':quality()
