from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def palette():
    v=read(D/'palette.csv')
    out=[]
    for c in '10':
        for group,n in [('hd','4'),('hd','2'),('test','4')]:
            data=[r for r in v if r['card']==c and r['split']==group and r['n']==n]
            if not data:continue
            for tag in ['all']+sorted(set(x['clip'] for x in data)):
                g=[r for r in data if tag=='all' or tag==r['clip']]
                if 'final' in sys.argv and tag=='all':
                    assert len(g)==(54 if group=='test' else (36 if c=='1' else 16)*(int(n)-1))
                t=lambda k:sum(int(i[k]) for i in g)
                pct=lambda k,d='bad':round(t(k)*100/max(1,t(d)),3)
                row=dict(card=c,group=group,n=n,clip=tag,images=len(g),bad=t('bad'),large=pct('bad','pixels'),badSSE=pct('badSSE','sse'),one=pct('oneTap16'),box4=pct('warp4alone'),box5=pct('warpAndRaw'),box6=pct('outside18'),box6_24=pct('outside24'),box6_32=pct('outside32'),sseOutside=pct('sseOutside18','sse'),edgeBox=pct('edge_outside18','edge_bad'),edgeOne=pct('edge_oneTap16','edge_bad'),agree=pct('agreeWrong'),**{'r'+str(x):pct('local'+str(x),'outside18') for x in (0,1,2,4)},outsideBase2=pct('outsideBase2'),outsideBase8=pct('outsideBase8'))
                out.append(row)
                if tag=='all':print(row)
    save('palette_summary',out)
def support():
    v=read(D/'neighbors.csv')
    out=[]
    for c in '10':
        for tag in ['all','double']:
            for radius in ('16','32','64','128'):
                data=[r for r in v if r['card']==c and r['kind']==tag and r['r']==radius]
                for name in ['all','omit_pubg','gap2','gap4']+sorted(set(x['clip'] for x in data)):
                    g=[r for r in data if name=='all' or name=='omit_pubg' and not r['clip'].startswith('p') or name=='gap'+r['gap'] or name==r['clip']]
                    t=lambda k:sum(int(i[k]) for i in g)
                    div=2 if tag=='double' else 1
                    out.append(dict(card=c,kind=tag,r=radius,scope=name,**{k:t(k)//div for k in list(data[0])[6:]}))
    save('support',out)
if __name__=='__main__':palette();support()
