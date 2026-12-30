"""Verify the frozen runs, re-pair GPU samples and print metrics. No build or GPU required."""
import csv
import hashlib
import io
from pathlib import Path
from random import Random
from statistics import median
import sys
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]/'build/geometry091'
MODES = (0,71,11,12,13,21,22,31,32)
FILES = ['checks','timing','matched','lines_final','segments','reference','stream','synthetic','motion']
FILES += [p+'/'+f for p in ('rapid','reg','amd') for f in ('photo','tracks')]
SOURCE = ['lab.py','variants.py','affine.hlsl','boundary.hlsl','adaptive.hlsl','gallery.py','TEST.md']
ARCHIVE = HERE/'records.zip'


def check(test, why):
    if not test:
        raise ValueError(why)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def table(b):
    return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))


def group(rows, keys):
    result = {}
    for r in rows:
        key = tuple(r[k] for k in keys.split())
        result.setdefault(key,[]).append(r)
    return result


def paired(rows, keys, count, same='', modes=MODES):
    groups = group(rows,keys)
    check(len(groups)==count,(keys,len(groups),count))
    for key, g in groups.items():
        check(sorted(int(r['mode']) for r in g)==sorted(modes),key)
        for column in same.split():
            check(len({r[column] for r in g})==1,(key,column))
    return groups


def total(rows, m, k):
    return sum(float(r[k]) for r in rows if r['mode']==str(m))


def delta(rows,m,k):
    return 100*(total(rows,m,k)/total(rows,0,k)-1)


def summary(rows, fields):
    print('mode',fields)
    for m in MODES[1:]:
        print(m,*(f'{delta(rows,m,k):+.3f}' for k in fields.split()))


def intervals(rows, key):
    """Pair within recording, resample whole recordings instead of individual points."""
    by_clip=list(group(rows,'clip').values())
    rng=Random(20261230)
    idx=range(len(by_clip))
    samples=[rng.choices(idx,k=len(by_clip)) for _ in range(5000)]
    base=[total(g,0,key) for g in by_clip]
    denominators=[sum(base[i] for i in sample) for sample in samples]
    print(key,len(base),'recordings, paired percentile interval %')
    for m in MODES[1:]:
        x=[total(g,m,key) for g in by_clip]
        effects=sorted(100*(sum(x[i] for i in sample)/den-1) for sample,den in zip(samples,denominators) if den)
        print(m,f'{effects[125]:+.3f} {effects[-126]:+.3f}')


def percent95(a):
    a = sorted(a)
    f = (len(a)-1)*.95
    i = int(f)
    return a[i]+(a[i+1]-a[i])*(f-i)


def timings(rows,rates):
    blocks = group(rows,'device n')
    check(len(blocks)==2*len(rates) and {int(k[1]) for k in blocks}==set(rates),'devices/rates')
    for key, group_rows in sorted(blocks.items()):
        pairs = paired(group_rows,'clip start rep',108)
        check(len(group(group_rows,'clip start'))==6,'timing windows')
        print(*key,'mode, total p50/p95, paired ms and %')
        values = {m:[total(r,m,'total') for r in pairs.values()] for m in MODES}
        for m,x in values.items():
            check(min(x)>0,'timing')
            d = median(a-b for a,b in zip(x,values[0]))
            frac = median(a/b-1 for a,b in zip(x,values[0]))
            print(m,f'{median(x):.3f} {percent95(x):.3f} {d:+.3f} {100*frac:+.2f}')


def audit(data,detail):
    prev = HERE.parent/'temporal091/records.zip'
    check(digest(prev.read_bytes())=='2b4e7353635ae32a592f5ad6e42b550856e6d17b9842912b570547b7658df4ba','previous archive')
    with ZipFile(prev) as z:
        old = ZipFile(io.BytesIO(z.read('micro091/records.zip')))
    def read(name):
        return table(data['results/'+name+'.csv'])
    paired(read('checks'),'device n',10,modes=MODES+(99,))
    for row in read('checks'):
        check(not any(int(row[k]) for k in ('mid','still','cut','reset')),row)
        check(int(row['mode']) not in (0,99) or not int(row['identity']),row)
    for label, before, size in [('rapid','final_nv',30),('reg','final_reg',42),('amd','final_amd',30)]:
        photo, tracks = read(label+'/photo'), read(label+'/tracks')
        groups = paired(photo,'clip start n k',size*9,'true_edges')
        ref = table(old.read(before+'/photo.csv'))
        base = {k:(g[0]['sse'],g[0]['border']) for k,g in group([r for r in ref if r['mode']=='0' and int(r['n'])%2==0],'clip start n k').items()}
        actual = {k:(r['sse'],r['border']) for k,v in groups.items() for r in v if r['mode']=='0'}
        check(base==actual,label+' vs archived baseline')
        needed = {(a,b,c) for a,b,c,_ in groups}
        got = paired(tracks,'clip start n',len(group(tracks,'clip start n')),'common steps neighbours')
        check(set(got)<=needed and len(got)>=len(needed)-2,'tracking')
        print(label,len(groups),'frames per mode, trajectories',len(got))
        summary(photo,'sse border missing')
        summary(tracks,'distortion acceleration')
        print('mode, individual frames better/worse by >0.5%, best and worst %')
        for m in MODES[1:]:
            changes=[delta(g,m,'sse') for g in groups.values()]
            print(m,sum(x<-.5 for x in changes),sum(x>.5 for x in changes),
                  f'{min(changes):+.3f} {max(changes):+.3f}')
        if detail and label=='rapid':
            intervals(tracks,'distortion')
            intervals(photo,'sse')
        if detail:
            for n in ('2','4','6'):
                print(label,n)
                summary([r for r in photo if r['n']==n],'sse border missing')
                summary([r for r in tracks if r['n']==n],'distortion acceleration')
    prior=table(old.read('segments.csv'))
    old.close()
    for name, n in [('reference','2'),('stream','4'),('stream','6')]:
        rows=[r for r in read(name) if r['n']==n]
        paired(rows,'clip start frame',210,'moving common pairs')
        windows=group(rows,'clip start')
        check(len(windows)==42,'replay windows')
        print(name,n,'relative %, total %, windows improved, over 3 px')
        if detail:
            intervals(rows,'relative')
        for m in MODES:
            wins=sum(total(g,m,'relative')<total(g,0,'relative') for g in windows.values())
            print(m,f"{delta(rows,m,'relative'):+.3f} {delta(rows,m,'total'):+.3f}",wins,int(total(rows,m,'over3')))
    lines=read('lines_final')
    paired(lines,'clip start span n',216,'selected shared')
    seg=read('segments')
    check(len(seg)==total(lines,0,'shared') and total(lines,0,'selected')==9810,'lines')
    print(len(seg),'lines, mean bend, >0.5, fixed, new, >1, penalty %')
    for m in MODES:
        values=[(float(r['m0']),float(r['m'+str(m)])) for r in seg]
        fixed=sum(a>.5>=b for a,b in values)
        added=sum(a<=.5<b for a,b in values)
        count=sum(b>.5 for a,b in values)
        check(count==total(lines,m,'overhalf') and abs(sum(b for a,b in values)-total(lines,m,'bend'))<.001,m)
        print(m,f"{total(lines,m,'bend')/len(seg):.5f}",count,fixed,added,sum(b>1 for a,b in values),f"{delta(lines,m,'penalty'):+.3f}")
    coords='clip start span n x1 y1 x2 y2'
    shared=group(prior,coords)
    common=[(v[0],shared[k][0]) for k,v in group(seg,coords).items() if k in shared]
    check(all(a['m0']==b['m0'] and a['m71']==b['m71'] for a,b in common),'common segment baseline')
    print('intersection',len(common),'above 0.5 / 1px')
    for m in MODES:
        print(m,*(sum(float(a['m'+str(m)])>t for a,b in common) for t in (.5,1.)))
    syn,motion=read('synthetic'),read('motion')
    paired(syn,'kind seed axis amount k',180)
    paired(motion,'kind seed axis amount',36,'shared pairs')
    print('synthetic, rotation+foreground+HUD')
    for r in syn:
        check(int(r['sse'])==sum(int(r[k]) for k in ('both','one','none'))==int(r['border'])+int(r['inside']),'region sums')
    summary([r for r in syn if r['kind']=='layer'],'sse exposed rim core hud')
    summary([r for r in motion if r['kind']=='layer'],'deformation jitter')
    timings(read('timing'),(2,4,6))
    print('fixed input gap = 2 recorded frames')
    timings(read('matched'),(6,))


def main():
    if '--pack' in sys.argv:
        data={name:(HERE/name).read_bytes() for name in SOURCE}
        for key in FILES:
            data['results/'+key+'.csv']=(WORK/(key+'.csv')).read_bytes()
        audit(data,False)
        with ZipFile(ARCHIVE,'w',compression=ZIP_DEFLATED,compresslevel=9) as z:
            for key,b in data.items():
                z.writestr(key,b)
        with (HERE/'index.csv').open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(['file','bytes','sha256'])
            for name,b in data.items():
                w.writerow([name,len(b),digest(b)])
        ARCHIVE.with_suffix('.zip.sha256').write_text(digest(ARCHIVE.read_bytes())+'  records.zip\n',encoding='utf8')
        return
    check(digest(ARCHIVE.read_bytes())==ARCHIVE.with_suffix('.zip.sha256').read_text().split()[0],'archive')
    with ZipFile(ARCHIVE) as z:
        data={name:z.read(name) for name in z.namelist()}
        check(len(data)==len(z.namelist()),'duplicates')
    rows=table((HERE/'index.csv').read_bytes())
    check(list(data)==[r['file'] for r in rows]==SOURCE+['results/'+k+'.csv' for k in FILES],'manifest')
    for r in rows:
        b=data[r['file']]
        check(len(b)==int(r['bytes']) and digest(b)==r['sha256'],r['file'])
    audit(data,'--detail' in sys.argv)
    print('OK',len(FILES),'CSV files,',len(SOURCE),'lab files')


if __name__=='__main__':
    main()
