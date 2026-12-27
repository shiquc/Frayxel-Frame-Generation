from experiments.turn_accel.probe import ROOT,cv,np,pair,advance,wall,table,state
from experiments.history.evaluate import clips
from experiments.flow15.evaluate import scene

def rgba(x):return cv.cvtColor(x,cv.COLOR_RGB2RGBA)

def extras():
    for tag,prev,seq in clips(ROOT.parent/'.test-tmp',[2,4],1920,'all'):
        yield 'game',tag,len(seq)-1,rgba(prev),[rgba(x) for x in seq]
    for fov in (85,95,100):
        for name,a,b in [('uniform',8,8),('reverse',8,-8),('stop',8,0),('faster',4,10),('slower',10,6),('start',0,8)]:
            for sign in (-1,1):
                angles=np.radians(np.array([-a,0,b/2-(b-a)/8 if name in ('faster','slower','start') else b/2,b])*sign)
                past,x,m,y=scene(8000+fov,'yaw',0,fov,1920,angles)
                yield name,f'{fov}/{sign}',2,rgba(past),[rgba(k) for k in (x,m,y)]

def bench(out,base,g):
    with (out/'time.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'frame gap round method flow fusion')
        for i,n,prev,seq in wall([354,356,407,441,659,812]):
            modes=['base','verify','full']
            print('bench',i,n,flush=True)
            for k in range(-4,14):
                for j in range(3):
                    name=modes[(k+j)%3]
                    gpu=base if name=='base' else g
                    if gpu is g and g.lib.fxCurve(g.handle,float(name=='full'),2):g._fail()
                    pair(gpu,prev,seq[0],2)
                    advance(gpu,seq[-1],n)
                    a,b=gpu.timing.flow_ms,gpu.timing.fusion_ms
                    if k>=0:
                        assert min(a,b)>0
                        log.writerow([i,n,k,name,a,b])
