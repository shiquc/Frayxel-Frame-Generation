"""T600. Adjacent endpoint check and diagnostic crops at +1 horizontal."""
from experiments.grid_shift.run import *
from experiments.turn_scenes.viewer import NAMES
import json

def cropdata(out,c,i,k,ref,u,v):
    # Predefined box size. Show where differences are largest, not average.
    a,b=roi(u),roi(v,1)
    hh,ww=144,240
    m=peak(a,b)
    field=cv.boxFilter(m,cv.CV_32F,(ww,hh),normalize=False)[hh//2:-hh//2,ww//2:-ww//2]
    y,x=map(int,np.unravel_index(field.argmax(),field.shape))
    x+=160
    y+=160
    box=[im[y:y+hh,x+d:x+d+ww] for im,d in [(ref,0),(u,0),(v,1)]]
    h,w=ref.shape[:2]
    ctx=cv.resize(ref,(480,270),interpolation=cv.INTER_AREA)
    cv.rectangle(ctx,(round(x*480/w),round(y*270/h)),(round((x+ww)*480/w),round((y+hh)*270/h)),(255,210,0,255),2)
    path=out/'crops'/f'{c}-{i}'
    assert cv.imwrite(str(path)+'.png',cv.cvtColor(np.hstack(box),cv.COLOR_RGBA2BGR))
    assert cv.imwrite(str(path)+'.jpg',cv.cvtColor(ctx,cv.COLOR_RGBA2BGR))
    e=[round(cv.norm(box[0],im,cv.NORM_L1)/(3*hh*ww),2) for im in box[1:]]
    return [c,NAMES[c],i,k,x,y,*e,round(float(field.max())/(hh*ww),2)]

def run(out):
    (out/'crops').mkdir()
    with devices(BUILD,1,['base']) as dev,(out/'extra.csv').open('x',newline='') as file,(out/'crops.csv').open('x',encoding='utf8',newline='') as tags:
        g=dev['base']
        log=table(file,'clip center rank first x y cutA cutB pixels diff8 diff32 pad8 core core8')
        boxes=table(tags,'clip name center rank x y orig_mae shift_mae change')
        for c,i,group,k,s in clips():
            for j in (0,1,2):
                a,b=(s[1],s[3]) if j==0 else s[j:j+2]
                base,flag=render(g,a,b,2)
                for x,y in [(1,0),(4,0),(0,1)]:
                    u,cut=render(g,shift(a,x,y),shift(b,x,y),2)
                    refl,flag2=render(g,shift(a,x,y,cv.BORDER_REFLECT_101),shift(b,x,y,cv.BORDER_REFLECT_101),2)
                    assert flag2==cut
                    m=peak(roi(base[0]),roi(u[0],x,y))
                    pad=peak(roi(refl[0],x,y),roi(u[0],x,y))
                    deep=m[96:-96,96:-96]
                    log.writerow([c,i,k,j,x,y,flag,cut,m.size,count(mask(m,8)),count(mask(m,32)),count(mask(pad,8)),deep.size,count(mask(deep,8))])
                    if j==0 and x==1 and not flag and not cut:
                        boxes.writerow(cropdata(out,c,i,k,s[2],base[0],u[0]))
            print(c,i,flush=True)
if __name__=='__main__':
    run(Path(sys.argv[1]))
