"""Read back identical crops on the same endpoints. Check each SSE before saving."""
from experiments.texture_pyramid.layers import *

def review(work):
    out=work/'layers'
    raw=load(out,'games')
    assert len(raw)==5120
    summary=load(HERE/'results/layers','batches')
    rows=[]
    with methods(out,1,['base','light']) as gpu:
        dev={'base':gpu['base'],**{k:Select(gpu['light'],v) for k,v in LEVELS.items()}}
        for row in load(HERE.parent/'showcase080/results','sources'):
            c=row['id']
            if c not in ('0','2','5','9'):continue
            selected=set()
            for m in LEVELS:
                data=[r for r in summary if r['card']=='1' and r['method']==m and r['clip']==c]
                for choose in (max,min):
                    q=choose(data,key=lambda r:float(r['sse']))
                    selected.add((int(q['start']),int(q['n'])))
            for start,seq in sequences(row):
                for n in [2,4]:
                    if (start,n) not in selected:continue
                    frames={m:pair(g,seq[0],seq[n],n) for m,g in dev.items()}
                    ref=[r for r in raw if r['clip']==c and r['start']==str(start) and r['n']==str(n) and r['card']=='1']
                    for j,r in enumerate(seq[1:n],1):
                        sse={m:round(cv.norm(u[j-1],r,cv.NORM_L2SQR)) for m,u in frames.items()}
                        assert sse=={z['method']:int(z['sse']) for z in ref if int(z['slot'])==j}
                        best=-1
                        for m in LEVELS:
                            d=peak(frames['base'][j-1],r).astype(np.float32)-peak(frames[m][j-1],r)
                            a,b,lo,hi=cv.minMaxLoc(cv.boxFilter(d,-1,(96,64)))
                            if max(-a,b)>best:
                                best=max(-a,b)
                                x,y=lo if -a>b else hi
                        x=max(0,min(x-128,r.shape[1]-256))
                        y=max(0,min(y-80,r.shape[0]-160))
                        name=f'view_{c}_{start}_{n}_{j}.png'
                        strip=np.hstack([im[y:y+160,x:x+256] for im in [r,*[u[j-1] for u in frames.values()]]])
                        assert cv.imwrite(str(out/name),cv.cvtColor(strip,cv.COLOR_RGBA2BGR))
                        rows.append([c,start,n,j,x,y,*[change(sse[m],sse['base']) for m in LEVELS],name])
    save(HERE/'results/layers','review','clip start n slot x y light lower middle file',rows)

if __name__=='__main__':review(Path(sys.argv[1]))
