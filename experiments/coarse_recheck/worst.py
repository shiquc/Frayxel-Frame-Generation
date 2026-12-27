"""Reproduce the largest relative real-frame regression on the main motion set."""
from experiments.coarse_recheck.probe import *

def render(work):
    data=load(HERE/'results','losses')
    row=max((r for r in data if r['method']=='agree' and r['card']=='1' and r['group']=='motion'),
            key=lambda r:float(r['sse']))
    c,i,group,n=key(row)
    slot=int(row['slot'])
    frames=next(s for name,k,g,s in cases.bench.cases('grid')
                if (name,str(k),g,str(len(s)-1))==key(row))
    recorded={r['method']:r for r in load(work/'full','phases') if key(r)==key(row)
              and r['card']=='1' and int(r['slot'])==slot}
    with methods(work,1,['base','guard','agree']) as dev:
        images=[frames[slot]]
        for m,g in dev.items():
            image=pair(g,frames[0],frames[-1],int(n))[slot-1].copy()
            value=recorded['agree']['sse0'] if m=='base' else recorded[m]['sse']
            assert round(cv.norm(frames[slot],image,cv.NORM_L2SQR))==int(value)
            images.append(image)
    r,base,_,agree=images
    diff=peak(r,agree).astype(np.float32)-peak(r,base)
    _,_,_,(x,y)=cv.minMaxLoc(cv.boxFilter(diff,-1,(96,64)))
    x=min(max(x-128,0),r.shape[1]-256)
    y=min(max(y-80,0),r.shape[0]-160)
    crop=np.hstack([a[y:y+160,x:x+256] for a in images])
    dest=work/'full'/f'loss_{c}_{i}_{n}_{slot}.png'
    assert cv.imwrite(str(dest),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
    print(dest,x,y)

if __name__=='__main__':render(Path(sys.argv[1]))
