"""Pick detail examples after the test, in either direction."""
from experiments.grid_shift.run import *

def run(out):
    dst=out/'detail'
    dst.mkdir()
    with devices(BUILD,1,['base']) as dev,(dst/'info.csv').open('x',newline='') as file:
        log=table(file,'clip center rank x y orig shift')
        for c,i,group,k,s in clips():
            a,ref,b=s[1:4]
            u,cut=render(dev['base'],a,b,2)
            v,flag=render(dev['base'],shift(a,1,0),shift(b,1,0),2)
            if cut or flag:continue
            err=[cv.cvtColor(cv.absdiff(roi(ref),r),cv.COLOR_RGBA2GRAY) for r in (roi(u[0]),roi(v[0],1))]
            d=cv.boxFilter(cv.subtract(*err,dtype=cv.CV_32F),-1,(64,48))
            y,x=np.unravel_index(np.abs(d[40:-40,66:-66]).argmax(),d[40:-40,66:-66].shape)
            x,y=int(x)+162,int(y)+160
            ims=[r[y:y+80,x+t:x+t+128] for r,t in [(ref,0),(u[0],0),(v[0],1)]]
            z=cv.cvtColor(np.hstack(ims),cv.COLOR_RGBA2BGR)
            src=dst/f'{c}-{i}'
            assert cv.imwrite(str(src)+'.png',z)
            ctx=cv.resize(ref,(480,270),interpolation=cv.INTER_AREA)
            h,w=ref.shape[:2]
            cv.rectangle(ctx,(round(x*480/w),round(y*270/h)),(round((x+128)*480/w),round((y+80)*270/h)),(255,210,0,255),2)
            assert cv.imwrite(str(src)+'.jpg',cv.cvtColor(ctx,cv.COLOR_RGBA2BGR))
            log.writerow([c,i,k,x,y,*[round(cv.norm(ims[0],r,cv.NORM_L1)/(3*80*128),2) for r in ims[1:]]])

if __name__=='__main__':run(Path(sys.argv[1]))
