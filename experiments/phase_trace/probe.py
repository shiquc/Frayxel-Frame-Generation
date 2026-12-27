"""Read out both warp samples, their coordinates, and successive RGB estimates."""
from experiments.coarse_recheck.probe import *
from experiments.edge_interp.probe import SOURCE_FILE
from experiments.coarse_recheck.report import REAL
from experiments.coarse_adapt.cases import bench,pan_windows

DIR=Path(__file__).parent
BACK=TMP/'frayxel-recheck084'/'full'
FOCUS=('p171636','1024','motion')
def history(card):
    data={(r['clip'],r['center'],r['group'],int(r['slot'])):(int(r['sse0']),int(r['sse']))
        for r in load(BACK,'phases') if r['method']=='agree' and r['n']=='4'
        and r['group'] in REAL and r['card']==str(card)}
    assert len(data)==66
    return data

def scenes():
    sel={k[:3] for k in history(1)}
    assert sel=={k[:3] for k in history(0)} and len(sel)==22
    for source in (bench.cases('grid'),pan_windows(),((c,i,g,s) for c,i,g,_,s in blind.frames(PICKS))):
        for c,i,g,s in source:
            k=(c,str(i),g)
            if k in sel and len(s)==5:
                sel.remove(k)
                yield k,s
    assert not sel

def instrument():
    s=SOURCE_FILE.read_text(encoding='utf8')
    s=edit(s,'struct Candidate {','''float3 positionBytes(float2 delta) {
    uint2 xy=uint2(clamp(round(4*delta)+2048,0,4095));
    return float3(xy.x&255,xy.y&255,(xy.x>>8)+16*(xy.y>>8))/255.0;
}
struct Candidate {
    float2 source;
    float3 before;''')
    s=edit(s,'c.rgb = colorAt(samplePos, reverse);','''c.rgb = colorAt(samplePos, reverse);
    c.source = samplePos;
    c.before = c.rgb;''')
    s=edit(s,'    rgb += bias * (a.rgb - b.rgb);','''    float3 repaired = rgb;
    rgb += bias * (a.rgb - b.rgb);
    float3 biased = rgb;''')
    s=edit(s,'    rgb = lerp(rgb, raw, fallback);','''    rgb = lerp(rgb, raw, fallback);
    uint mode=uint(weights[0].z);
    if (mode==1) rgb=a.before;
    if (mode==2) rgb=b.before;
    if (mode==3) rgb=a.before*PHASE.y + b.before*PHASE.x;
    if (mode==4) rgb=repaired;
    if (mode==5) rgb=biased;
    if (mode==6) rgb=positionBytes(a.source-id);
    if (mode==7) rgb=positionBytes(b.source-id);
    if (mode==8) rgb=float3(fallback, saturate(miss/4), 0.5+bias);''')
    s=edit(s,'all(atGrid(id) == 0) && all(fixedColor == imageB[id].rgb)',
              'weights[0].z==0 && all(atGrid(id) == 0) && all(fixedColor == imageB[id].rgb)')
    # Positive modes >= 11 select t=.05 ... .45 and 1-t. Never change motion.
    for idx,code in enumerate(['weights[30].yz','weights[0].xy']):
        t='((weights[0].z-10.0)/20.0)'
        choice='float2('+t+',1-'+t+')'
        assert s.count('PHASE = '+code+';')==2
        s=s.replace('PHASE = '+code+';', 'PHASE = weights[0].z>10 ? '+choice+('.yx' if idx else '')+' : '+code+';',1)
    return s

def bind(work,g):
    path=work/'trace.hlsl'
    src=instrument()
    if path.exists():assert path.read_text(encoding='utf8')==src
    else:path.write_text(src,encoding='utf8')
    swap=g.lib.fxSwapCompose
    swap.argtypes=[ct.c_void_p,ct.c_wchar_p]
    if swap(g.handle,str(path)):raise RuntimeError(g.lib.fxLastError())
    hook=g.lib.fxStage
    hook.argtypes=[ct.c_void_p,ct.c_int]
    hook.restype=None
    return lambda mode: hook(g.handle,mode)

def sse(a,b):
    return round(cv.norm(a,b,cv.NORM_L2SQR))

def decode(im):
    rgb=im[:,:,:3].astype(np.int32)
    high=rgb[:,:,2]
    return (rgb[:,:,:2]+256*np.stack((high%16,high//16),axis=2)-2048).astype(np.float32)*.25

def rgbwrite(out,img):
    assert cv.imwrite(str(out),cv.cvtColor(img,cv.COLOR_RGBA2BGR))

if __name__=='__main__':
    work=Path(sys.argv[1])
    k,s=next((k,s) for k,s in scenes() if k==FOCUS)
    with methods(work,1,['base','agree']) as dev:
        for j,g in enumerate(dev.values()):
            u=pair(g,s[0],s[4],4)
            mode=bind(work,g)
            v=pair(g,s[0],s[4],4)
            print(k,np.count_nonzero(u!=v),[sse(x,y) for x,y in zip(s[1:4],v)])
            mode(15)
            v=pair(g,s[0],s[4],4)
            print('resample',np.count_nonzero(u!=v))
            mode(6)
            print(decode(pair(g,s[0],s[4],4)[0])[458,950])
