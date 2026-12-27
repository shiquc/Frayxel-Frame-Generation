"""Pair by clip/start/rate and keep the two selection rounds out of holdout counts."""
from experiments.edge_interp.report import (Path,sys,load,groups,compare,FIELDS,total,save,check_grid,timing)

def key(r):
    return r['clip'],r['center'],r['n'],r['method']

def summary(p,dst):
    dst.mkdir(exist_ok=True)
    check_grid(p)
    totals=[]
    detail=[]
    index={}
    controls=set()
    cols='method windows '+' '.join(FIELDS)+' fix harm sse_wins joint_wins best worst worst_clip worst_frame'
    for name,count in [('screen',160),('support2',80),('grid1',258),('grid0',172),('hd1',216),('hd0',144)]:
        rows=load(p/name,'quality')
        assert len(rows)==count and len({key(r) for r in rows})==count
        if name in ('grid0','hd0'):
            more=load(p/('mix0' if name=='grid0' else 'mixhd0'),'quality')
            assert len(more)==len(rows)
            assert [r for r in more if r['method']=='base']==[r for r in rows if r['method']=='base']
            rows.extend(r for r in more if r['method']=='blend')
        if name in ('screen','support2'):
            for r in rows:
                if key(r) in index:assert index[key(r)]==r
                index[key(r)]=r
                controls.add((r['clip'],r['center']))
                if r['method']=='same':
                    assert int(r['changes'])==0
                    assert dict(r,method='base')==index[key(dict(r,method='base'))]
        if name=='grid1':
            for r in rows:
                if key(r) in index:assert index[key(r)]==r
        if name.startswith('grid'):
            for k,g in groups(rows,'card n group'):
                for row in compare(g):totals.append([name,*k,*row])
            held=[r for r in rows if r['group']=='motion' and (r['clip'],r['center']) not in controls]
            for k,g in groups(held,'card n'):
                for row in compare(g):totals.append([name,*k,'held',*row])
        for k,g in groups(rows,'card n'):
            for row in compare(g):totals.append([name,*k,'all',*row])
        if name[:2] in ('gr','hd'):
            for k,g in groups(rows,'card n clip'):
                for row in compare(g):detail.append([name,*k,*row])
    save(dst,'summary','test card n group '+cols,totals)
    save(dst,'clips','test card n clip '+cols,detail)
    adj=load(p,'adjacent')
    assert len(adj)==240
    old=load(p.parent/'frayxel-grid084','extra')
    prev={(r['clip'],r['center'],r['first']):r for r in old if r['x']=='1' and r['first']!='0'}
    for r in adj:
        ref=prev[r['clip'],r['center'],r['first']]
        assert r['base8']==ref['diff8'] and r['cut']==ref['cutA']
    output=[]
    for k,g in groups([r for r in adj if r['cut']=='0'],'group method'):
        output.append([*k,len(g),total(g,'pixels'),*[round(100*total(g,c)/total(g,'pixels'),5)
                     for c in ('base8','test8','changed8')],round(100*total(g,'changed_cells')/total(g,'cells'),5)])
    save(dst,'adjacent','group method pairs pixels base_pct test_pct changed_pct grid_changed_pct',output)

if __name__=='__main__':
    p,dst=map(Path,sys.argv[1:3])
    summary(p,dst)
    timing(p,dst)
