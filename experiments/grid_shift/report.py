"""Aggregate the raw CSVs without decoding footage or re-running a GPU."""
from pathlib import Path
import sys,csv
from collections import defaultdict
from statistics import median
from experiments.coarse_keep.archive import save

def load(p,n):
    with (p/(n+'.csv')).open(encoding='utf-8-sig') as fp:
        return list(csv.DictReader(fp))

def total(rows,key):
    return sum(int(r[key]) for r in rows)

def pct(a,b):
    return round(100*a/b,5) if b else ''

def stats(rows):
    def ratio(a,b='pixels'):return pct(total(rows,a),total(rows,b))
    return [len(rows),total(rows,'pixels'),ratio('diff8'),ratio('diff32'),ratio('edge8','edges'),
            ratio('bad0'),ratio('hit8','diff8'),ratio('hit8','bad0'),ratio('hit32','diff32'),
            total(rows,'fix'),total(rows,'harm'),pct(total(rows,'sse1')-total(rows,'sse0'),total(rows,'sse0')),
            round(median(100*int(r['diff8'])/int(r['pixels']) for r in rows),5)]

def groups(data,fields):
    bins=defaultdict(list)
    for r in data:bins[tuple(r[key] for key in fields.split())].append(r)
    return sorted(bins.items())

def report(p,dst):
    dst.mkdir(exist_ok=True)
    rows=load(p,'main')
    levels=load(p,'levels')
    more=load(p,'extra')
    win=load(p,'window')
    ctrl=load(p,'control')
    assert (len(rows),len(levels),len(more),len(win),len(ctrl))==(3300,1500,540,200,300)
    assert total(load(p,'verify'),'count')==320 and len(load(p,'rigid'))==48
    fields='clip center n slot card dx dy'
    ref={k:rs[0] for k,rs in groups(rows,fields)}
    assert len(ref)==len(rows)
    for r in rows+levels+win+ctrl:assert r['cut0']==r['cut1']
    for r in ctrl:
        if r['kind']=='still':assert int(r['delta_l1'])==int(r['sse0'])==int(r['sse1'])==0
    for r in levels:
        if r['dx']==r['dy']=='0':assert int(r['delta_l1'])==int(r['to_full_l1'])==0
        else:assert ref[tuple(r[c] for c in fields.split())]['sse0']==r['sse0']
    for r in more:
        assert r['cutA']==r['cutB']
        if r['first']=='0':
            u=ref[(r['clip'],r['center'],'2','1','1',r['x'],r['y'])]
            assert all(r[k]==u[k] for k in ('pixels','diff8','diff32'))
    cols='outputs pixels diff8_pct diff32_pct edge8_pct bad0_pct bad_in_diff8_pct bad_covered_pct bad_in_diff32_pct fix harm sse_change_pct median_diff8_pct'
    def collect(name,source,fields):
        save(dst,name,fields+' '+cols,[list(key)+stats(g) for key,g in groups(source,fields)])
    valid=[r for r in rows if r['cut0']=='0']
    collect('summary',valid,'card n group dx dy')
    collect('clips',[r for r in valid if r['group']=='motion' and r['dx']=='1'],'card n clip')
    collect('window',win,'dx dy')
    layer=[r for r in levels if r['group']=='motion' and r['dx']+r['dy']!='00']
    for r in valid:
        if r['group']=='motion' and r['n']=='2' and r['rank'] in ('0','6') and (r['dx'],r['dy']) in [('1','0'),('4','0'),('8','0'),('0','1')]:
            layer.append(dict(r,level='5'))
    collect('levels',layer,'card dx dy level')
    for r in more:
        r['group']='motion' if int(r['rank'])<16 else 'control'
        r['kind']='adjacent' if int(r['first']) else 'gap2'
    fields='kind group x y'
    save(dst,'extra',fields+' pairs pixels diff8_pct diff32_pct pad8_pct core8_pct',[
        list(key)+[len(g),total(g,'pixels'),*[pct(total(g,k),total(g,'pixels')) for k in ('diff8','diff32','pad8')],
                   pct(total(g,'core8'),total(g,'core'))] for key,g in groups([r for r in more if r['cutA']=='0'],fields)])
    fields='clip center group rank n cut0'
    save(dst,'samples',fields,[key for key,g in groups(rows,fields)])
    collect('rigid',load(p,'rigid'),'card texture vx vy dx dy')

if __name__=='__main__':report(Path(sys.argv[1]),Path(sys.argv[2]))
