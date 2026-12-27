"""Track the fixed loss crop by image registration, not by either flow."""
from experiments.phase_trace.probe import *
from experiments.phase_trace.tracks import length

def focus(work):
    out=work/'checked1'
    dest=DIR/'results'
    dest.mkdir(exist_ok=True)
    _,s=next((k,s) for k,s in scenes() if k==FOCUS)
    g=[cv.cvtColor(x,cv.COLOR_RGBA2GRAY) for x in s]
    rows=[]
    for x,y,w,h in [(835,380,256,160),(830,310,300,270),(752,390,264,225)]:
        matches=[]
        for img in g:
            _,v,_,(l,t)=cv.minMaxLoc(cv.matchTemplate(img,g[1][y:y+h,x:x+w],cv.TM_CCOEFF_NORMED))
            matches.append([l-x,t-y,v])
        pos=np.array(matches)[:,:2]
        d=pos[-1]-pos[0]
        phase=((pos-pos[0])@d)/(d@d)
        for i,(dx,dy,score) in enumerate(matches):
            rows.append([x,y,w,h,i,dx,dy,round(score,6),round(phase[i],6)])
        if x==835:
            offsets=pos
    save(dest,'registration','x y w h frame dx dy correlation progress',rows)
    rows=[]
    for m in ['base','agree']:
        for side,delta in [('a',offsets[0]),('b',offsets[4])]:
            samples=np.load(out/f'{m}_{side}_1.npy')
            rows.append([m,side,*delta,*np.median(samples,axis=(0,1)),round(np.median(length(samples-delta)),3),
                         int((np.abs(samples)>=511.75).any(2).sum())])
    save(dest,'samples','method side target_x target_y median_x median_y median_distance possibly_clipped',rows)
    def join(paths,name):
        pics=[cv.imread(str(path)) for path in paths]
        assert all(x.shape==(160,256,3) for x in pics)
        assert cv.imwrite(str(work/name),np.hstack(pics))
    join([out/'true_1.png',out/'base_final_1.png',work/'agree_nominal.png',work/'agree_geometry.png'],'position.png')
    join([out/f'true_{i}.png' for i in range(5)],'timeline.png')
    strip=[]
    for i,t in [(1,1),(2,8),(3,13)]:
        strip.append(np.hstack([cv.imread(str(out/(name+'.png'))) for name in
            [f'true_{i}',f'base_final_{i}',f'agree_final_{i}',f'agree_t{t}']]))
    assert cv.imwrite(str(work/'phases.png'),np.vstack(strip))

if __name__=='__main__':focus(Path(sys.argv[1]))
