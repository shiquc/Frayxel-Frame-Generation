"""Validate and reproduce the non-distributable footage experiment from its numeric evidence."""
import argparse
import csv
import io
import math
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import protocol as x
sys.path.append(str(x.ROOT))
import transfer_report as summary
from protocol import HERE,WORK,sha,parse,previous,read,s
import verify as earlier
from verify import check,paired,digest


SOURCE = ['PLAN.md','TEST.md','freeze.py','measure.py','gallery.py','examples.html','report.html','preview.py','bridge.py']
RAW = ['windows','fit','checks','timing','review','replay_fast','replay_middle_reg']
RAW += ['limit_'+k for k in ('lines','segments','stream','reference')]
RAW += [name+'/'+k for name in x.SUITES for k in ('photo','edges','tracks')]
RAW += [name+'/shaders' for name in x.TESTED]
RAW += ['confirmation','confirmation_host','native_map','compiled','port_pixels','loop/timing','port_time','port_mid']
DERIVED = ['scores','bands','compare','gpu','motion','native','pixels','frames']
ARCHIVE = HERE/'records.zip'


def inventory(rows):
    from experiments.game_library.seen import lookup
    lib = {v['id']:v for v in parse(x.LIB.read_bytes())}
    roster = x.clips()
    check(len(rows)==len(roster)==36,'window count')
    train = {w[2] for w in x.windows()}
    check(len(train)==21 and not train.intersection(x.SET),'recording split')
    check(len({w['decoded'] for w in rows})==len(rows),'duplicate clip windows')
    sources = set()
    for a,(c,title,role,start,file) in zip(rows,roster):
        check((a['clip'],a['game'],a['role'],int(a['start']),a['encoded'])==(c,title,role,start,file),'case metadata')
        check(lookup(lib[c],start,start+6)=='EXACT','registered intervals')
        w,h,ow,oh = map(int,(a['w'],a['h'],a['original_w'],a['original_h']))
        f = min(1,1920/max(ow,oh))
        check((w,h)==(round(ow*f),round(oh*f)) and min(w,h)>256,'preserve aspect')
        check(digest(a['decoded']) and digest(a['encoded']) and all(digest(a['frame'+str(i)]) for i in range(7)),
              'decoded frame hashes')
        check(int(a['duplicates'])==sum(a[f'frame{i}']==a[f'frame{i+1}'] for i in range(6)),'duplicate adjacent frames')
        check(0<float(a['fps'])<1000 and 0<=float(a['min_mae'])<=float(a['max_mae'])<=255,'input summary')
        sources.add(file)
    check(len(sources)==18,'file count')


def training(rows):
    ids = [520,*x.STUDENTS]
    check([int(r['mode']) for r in rows]==ids,'fit inventory')
    one = s.earlier('samples')
    two = [dict(r,gap=r['n'],glyph_count=r['count'],glyph_sha=r['digest']) for r in previous('signals')]
    expected = {i:s.d.training(items,0,2,'glyph') for i,items in enumerate((one,two))}
    for samples,stamp in expected.values():
        check(len(samples)==282 and {int(y['fold']) for y in samples}==set(range(1,10)) and digest(stamp),'training roster')
    teacher = previous('fit/1')[0]['teacher_s']
    for r,m,size,used in zip(rows,ids,(17,9,9,13,57),(45062,45062,12687,12789,12789)):
        check(r['source']==expected[int(m>=31000)][1] and int(r['seed'])==s.SEED,'source signature')
        check(int(r['params'])==size and int(r['samples'])==used,'sample and parameter count')
        check(int(r['steps'])==(6400 if m==32007 else 3600) and float(r['seconds'])>0,'optimizer')
        check(digest(r['json']) and digest(r['score']),'weight and shader digest')
        check((r['teacher_s'],r['teacher_r'])==(('','') if m==520 else (teacher,rows[0]['score'])),'teacher signatures')


def checks(data):
    devices = {r['device'] for r in previous('checks')}
    known = {}
    for name in x.TESTED:
        rows = data[name+'/shaders']
        check(tuple(int(r['mode']) for r in rows)==x.FULL,'fixed shader list')
        for a in rows:
            m = int(a['mode'])
            check(a['device'] in devices and a['device'].startswith('NVIDIA' if name=='portable' else 'AMD'),'device')
            check(digest(a['digest']) and known.setdefault(m,a['digest'])==a['digest'],'one shader per method')
    check(len(set(known.values()))==len(x.FULL),'shader code distinct')
    for name in ('fast','middle_reg'):
        table = paired(data['replay_'+name],'fold',x.REPLAY,'device')
        roster = {r['fold'] for r in previous('repeat/'+name.split('_')[0]+'/shaders')}
        check(set(table)=={(f,) for f in roster},'fold coverage')
        ref = {(r['fold'],int(r['mode'])):r['digest'] for r in previous('repeat/'+name.split('_')[0]+'/shaders')}
        for (f,),items in table.items():
            for m,r in items.items():
                check(digest(r['digest']) and r['device'].startswith('NVIDIA'),'replay shader')
                if m in (0,1000,*x.GRID):
                    check(r['digest']==known[m],'static shader replay')
                if (f,m) in ref:
                    check(ref[f,m]==r['digest'],'reused held weights')
    verify = {(chip,f,n,m) for chip in devices for f in (1,9) for n in range(2,7) for m in x.FULL}
    for a in data['checks']:
        m = int(a['mode'])
        verify.remove((a['device'],int(a['fold']),int(a['n']),m))
        check(known[m]==a['digest'] and all(a[k]=='0' for k in ('mid','still','reset')) and 0<=int(a['reverse'])<=1,
              'invariants')
    check(not verify,'check count')
    mapping = {(c,b):f for tag,f,c,b,*_ in s.d.native_sets() if tag=='six'}
    todo = {(chip,c,b,rep,m) for chip in devices for c,b in mapping for rep in range(2*len(x.FULL)) for m in x.FULL}
    for a in data['timing']:
        c,b = a['clip'],int(a['start'])
        todo.remove((a['device'],c,b,int(a['rep']),int(a['mode'])))
        flow,fuse,total = [float(a[k]) for k in ('flow','fusion','total')]
        check(a['n']=='6' and int(a['fold'])==mapping[c,b],'timing input')
        check(min(flow,fuse)>0 and math.isfinite(total) and math.isclose(flow+fuse,total),'GPU timestamps')
    check(not todo,'timings')


def suite(data,name,ids):
    roster = set(x.membership(name))
    photo = paired(data[name+'/photo'],'clip start n k',ids,'true_edges')
    track = paired(data[name+'/tracks'],'clip start n',ids,'count common steps neighbours')
    masks = paired(data[name+'/edges'],'clip start n k',ids,'stable high moving truth0 truth1 truth2 truth3')
    check(set(track)==roster and set(photo)==set(masks)=={(*key,str(k)) for key in roster for k in range(1,int(key[2]))},
          ('coverage',name))
    for key,items in photo.items():
        edges = masks[key]
        for m,r in items.items():
            a = edges[m]
            check(0<=int(r['border'])<=int(r['sse']) and 0<=int(r['extra'])<=int(r['generated']),'image sums')
            check(0<=int(a['high_sse'])<=int(a['stable_sse'])<=int(r['sse'])-int(a['moving_sse']),'pixel subsets')
            check(0<=int(a['high'])<=int(a['stable']) and int(a['moving'])>=0,'sample counts')
            for p,k in (('truth','true_edges'),('missing','missing'),('extra','extra')):
                check(int(a[p+'0'])+int(a[p+'1'])==int(r[k]),('edge perimeter',name,key,m,p))
            for j in '0123':
                b = int(edges[0]['missing'+j])
                miss,truth,lost,found,extra = [int(a[k+j]) for k in ('missing','truth','lost','found','extra')]
                check(0<=miss<=truth and extra>=0 and 0<=lost<=miss and 0<=found<=b,'band counts')
                check(miss-b==lost-found,'new and recovered contours')
    for r in data[name+'/tracks']:
        check(0<=int(r['common'])<=int(r['valid'])<=int(r['count']),'shared tracking')
        check(float(r['acceleration'])>=0 and float(r['distortion'])>=0,'finite errors')
    if name not in x.TESTED:
        for table,current in (('photo',photo),('edges',masks)):
            for r in previous('repeat/'+name+'/'+table):
                m = int(r['mode'])
                if m not in (0,1000,*x.CANDIDATES):
                    continue
                key = tuple(r[k] for k in ('clip','start','n','k'))
                got = current[key][m]
                check(all(r[k]==got[k] for k in r if k!='laplace'),('replayed',name,table,key,m))
    return photo


def review(data,photo):
    expected = list(x.selection(data['portable/photo']))
    clips = {(r['clip'],r['start']):r for r in data['windows']}
    items = paired(data['review'],'case k',x.VIEW,'clip start target student peer col row')
    check(len(items)==30,'gallery count')
    for i,c,b,j,m,peer in expected:
        pos = set()
        source = clips[c,str(b)]
        for k in range(1,6):
            for mode,r in items[str(i),str(k)].items():
                check((r['clip'],int(r['start']),int(r['target']),int(r['student']),int(r['peer']))==(c,b,j,m,peer),
                      'gallery selection')
                col,row = int(r['col']),int(r['row'])
                check(0<=col<=int(source['w'])-384 and 0<=row<=int(source['h'])-216,'gallery bounds')
                pos.add((col,row))
                check(r['full']==photo[c,str(b),'6',str(k)][mode]['sse'] and 0<=int(r['roi'])<=int(r['full']),
                      'gallery frame')
        check(len(pos)==1,'fixed region over time')


def compiled(data):
    sources = {}
    fixed = {int(a['mode']):a['digest'] for a in data['portable/shaders']}
    rows = data['native_map']
    check([int(a['mode']) for a in rows]==list(x.IDS[1:]),'native shader order')
    for a in rows:
        m,key = int(a['mode']),int(a['key'])
        check(key==x.KEY[m] and digest(a['source']) and digest(a['native']),'native kernel map')
        if m in fixed:
            check(fixed[m]==a['source'],'direct shaders match fixed deployment')
        slot = key if m==1000 else key%1000
        sources[slot] = a['native']
    check(len(set(sources.values()))==len(rows) and sources[1000]==fixed[1000],'native shaders distinct')
    todo = {(slot,fmt,role) for slot in sources for fmt in ('dxil','spv') for role in
            (['refine105'] if slot==1000 else [f'select{slot}_{k}' for k in ('flow','single','paired')])}
    binaries = {}
    for a in data['compiled']:
        slot = int(a['mode'])
        todo.remove((slot,a['format'],a['shader']))
        check(a['hlsl_sha256']==sources[slot] and digest(a['binary_sha256']) and int(a['bytes'])>0,'native binary')
        binaries[slot,a['format'],a['shader'].split('_')[-1]] = a['binary_sha256']
    check(not todo,'compiled kernels')
    for m,peer in x.ROLLED.items():
        for fmt in ('dxil','spv'):
            for role in ('flow','single','paired'):
                diff = binaries[x.KEY[m]%1000,fmt,role]!=binaries[x.KEY[peer]%1000,fmt,role]
                check(diff==(role=='paired'),'only paired binaries should differ')


def native_pixels(data):
    cards = {(r['api'],r['index']):r['device'] for r in previous('ports_smoke')}
    cards.update({('d3d11',k):cards['d3d12',k] for k in ('0','1')})
    grid = {(a['api'],a['card'],a['clip'],a['start'],a['k']):a['sse'] for a in previous('native_video')
            if a['set']=='six' and a['mode']=='1000'}
    active = defaultdict(int)
    inputs = [(c,t,6) for tag,_,c,t,*_ in s.d.native_sets() if tag=='six']
    inputs.extend(('odd',0,n) for n in range(2,7))
    todo = {(api,h,c,t,n,k,m) for api,h in cards for c,t,n in inputs for k in range(1,n) for m in x.ROLLED}
    for r in data['port_pixels']:
        api,h,c = r['api'],r['card'],r['clip']
        t,n,k,m,peer = [int(r[q]) for q in ('start','n','k','mode','peer')]
        todo.remove((api,h,c,t,n,k,m))
        check(x.ROLLED[m]==peer and r['device']==cards[api,h],'direct and loop pairing')
        size = 641*357 if c=='odd' else 1920*1080
        total,peak,changed,over1,over8 = [int(r[q]) for q in ('abs_sum','peak','changed','over1','over8')]
        check(0<=over8<=over1<=changed<=size and 0<=peak<=255,'pixel thresholds')
        check(max(peak,changed+over1+7*over8)<=total<=3*peak*changed,'pixel deltas')
        check(all((peak>q)==bool(y) for q,y in zip((0,1,8),(changed,over1,over8))),'peak threshold')
        if c=='odd':
            check(r['sse']==r['direct']=='','odd size has no ground truth')
        else:
            a,b = int(r['sse']),int(r['direct'])
            check(min(a,b)>=0 and abs(a-b)<=510*total,'true frame versus direct and loop')
        if n%2==0 and k==n//2:
            check(total==0,'unchanged middle phase')
        elif api!='d3d11' and c!='odd':
            active[api,h,m] += int(r['sse']!=grid[api,h,c,r['start'],r['k']])
    check(not todo,'every phase compared')
    check(len(active)==4*len(x.ROLLED) and all(n>0 for n in active.values()),'paired outputs differ from grid-only')


def native_times(data):
    devices = {(r['api'],r['index']):r['device'] for r in previous('ports_smoke')}
    scenes = [(c,b,f) for tag,f,c,b,*_ in s.d.native_sets() if tag=='six']
    files = data['confirmation_host']
    check([r['file'] for r in files]==['sdr_d3d12.exe','frayxel_d3d12.dll','base_d3d12.dll'] and
          all(digest(r['digest']) and int(r['bytes'])>0 for r in files),'confirmation binaries')
    old = {(r['api'],r['card'],r['clip'],int(r['start']),int(r['mode'])):r for r in previous('native_mid')}
    mids = {}
    for name in ('confirmation','port_mid','port_time'):
        again = name=='confirmation'
        ids,platforms = (x.CONFIRM,[('d3d12','0')]) if again else (x.IDS,devices)
        reps = [-1] if name=='port_mid' else range(40)
        todo = {(a,h,c,b,f,m,j) for a,h in platforms for c,b,f in scenes for m in ids for j in reps}
        for r in data[name]:
            a,h,c = r['api'],r['card'],r['clip']
            b,f,m,j = int(r['start']),int(r['fold']),int(r['mode']),int(r.get('rep','-1'))
            todo.remove((a,h,c,b,f,m,j))
            check(r['device']==devices[a,h] and int(r['key'])==(s.native_key(f,m) if again else x.KEY[m]),'GPU slot')
            if j>=0:
                check(r['side']==x.SIDE[j%4] and 0<float(r['total'])<math.inf,'timing side and cost')
            if 'sse' in r:
                key = a,h,c,b,m
                check(0<=int(r['border'])<=int(r['sse']),'benchmark midpoint')
                if again or m in (0,1000):
                    check(all(old[key][z]==r[z] for z in ('sse','border','device','key')),'previous control match')
                if not again:
                    mids[key] = r['sse'],r['border']
        check(not todo,'native timing coverage '+name)
    for (a,h,c,b,m),errors in mids.items():
        if m in x.ROLLED:
            check(mids[a,h,c,b,x.ROLLED[m]]==errors,'paired path does not alter standalone midpoint')
    for a,h in devices:
        for m in x.ROLLED:
            check(any(mids[a,h,c,b,m]!=mids[a,h,c,b,1000] for c,b,_ in scenes),'active correction at benchmark midpoint')
    cards = {devices['d3d12',k] for k in ('0','1')}
    todo = {(dev,c,b,f,m,i) for dev in cards for c,b,f in scenes for m in x.IDS for i in range(2*len(x.IDS))}
    for r in data['loop/timing']:
        todo.remove((r['device'],r['clip'],int(r['start']),int(r['fold']),int(r['mode']),int(r['rep'])))
        flow,fuse,total = [float(r[k]) for k in ('flow','fusion','total')]
        check(r['n']=='6' and min(flow,fuse)>0 and math.isfinite(total) and math.isclose(flow+fuse,total),'D3D11 times')
    check(not todo,'D3D11 timing coverage')


def validate(data):
    x.parent()
    inventory(data['windows'])
    training(data['fit'])
    for name,ids in x.SUITES.items():
        photo = suite(data,name,ids)
        if name=='portable':
            review(data,photo)
    earlier.audit_motion(data,'limit_',x.REPLAY)
    checks(data)
    compiled(data)
    native_pixels(data)
    native_times(data)


def crosscheck(tables):
    base = {(r['suite'],int(r['mode'])):r for r in parse(tables['scores']) if r['group']=='all'}
    groups = {(r['device'].split()[0],int(r['mode'])):r for r in parse(tables['gpu']) if r['clip']=='all'}
    signed = {}
    for (name,m),r in base.items():
        count = 324 if name in x.TESTED else {'fast':270,'reg':378,'middle':252}[name]
        check(int(r['frames'])==count and 0<=int(r['supported'])<=int(r['sequences']),'summary size')
        check(int(r['miss_count'])-int(base[name,0]['miss_count'])==int(r['newly_lost'])-int(r['recovered']),
              'perimeter sum')
        check(0<=int(r['worse_half'])+int(r['perfect'])<=count,'frame count')
    for r in parse(tables['compare']):
        name,m,b,k = r['suite'],int(r['mode']),int(r['peer']),r['metric']
        check(int(r['games'])==sum(int(r[h]) for h in ('wins','ties','losses')),'comparison by title')
        gpu = groups['AMD' if name=='integrated' else 'NVIDIA',m]
        if b==0:
            check(base[name,m][k]==r['pooled'] and gpu['cost']==r['cost'] and gpu['delta95']==r['delta95'],'stock delta')
        if b in (1000,31012):
            check(gpu['vs_grid' if b==1000 else 'vs_linear']==r['cost'],'direct GPU comparison')
        if m==b:
            check(float(r['cost'])==0 and float(r['pooled'])==0,'self comparison')
        signed[name,m,b] = float(r['cost'])
    expected = {(name,m,b) for name,ids in x.SUITES.items() for m in ids for b in ids}
    check(set(signed)==expected and all(abs(v+signed[name,b,m])<1e-8 for (name,m,b),v in signed.items()),
          'symmetric cost coverage')
    frame = {(z['suite'],int(z['mode']),int(z['peer'])):z for z in parse(tables['frames'])}
    check(set(frame)==expected,'frame comparison coverage')
    for (name,m,b),z in frame.items():
        check(z['worse']==frame[name,b,m]['better'] and
              int(z['frames'])==sum(int(z[k]) for k in ('better','equal','worse')),'symmetric frame count')
        check(0<=int(z['worse_half'])+int(z['perfect'])<=int(z['worse']),'tail failures')
        if b==0:
            check(all(z[k]==base[name,m][k] for k in ('frames','worst','worse_half','perfect','clip','start','n','k')),
                  'worst frame matches stock summary')
        check(int(z['reference'])>0 and math.isclose(summary.pct(int(z['sse']),int(z['reference'])),float(z['worst']),
                                                    abs_tol=1e-8),'worst frame ratio')
    px = parse(tables['pixels'])
    check(len(px)==18 and all(int(r['frames'])==45 and int(r['pixels'])==30*1920*1080+15*641*357 for r in px),
          'pixel denominators')
    check(sum(int(r['affected']) for r in px)<=810,'pixel comparisons')
    hosts = parse(tables['native'])
    check(len(hosts)==(2*len(x.CONFIRM)+6*len(x.IDS))*7,'platform aggregates')
    for r in hosts:
        count = (16 if r['api']=='d3d11' else 10)*(6 if r['clip']=='all' else 1)
        check(int(r['count'])==count and float(r['baseline'])>0 and float(r['median'])>0,'time denominator')


def members():
    return SOURCE+['results/'+k+'.csv' for k in RAW+DERIVED]


def unpacked():
    x.parent()
    data = ARCHIVE.read_bytes()
    check((HERE/'records.zip.sha256').read_text().split()==[sha(data),'records.zip'],'archive hash')
    manifest = parse((HERE/'index.csv').read_bytes())
    with ZipFile(io.BytesIO(data)) as z:
        check(z.namelist()==members()==[r['file'] for r in manifest],'member inventory')
        items = {name:z.read(name) for name in members()}
    check(all(int(r['bytes'])==len(items[r['file']]) and sha(items[r['file']])==r['sha256'] for r in manifest),
          'archive file sizes and digests')
    return items


def pack(items):
    tmp = HERE/'records.zip.new'
    with ZipFile(tmp,'w') as z:
        for name in members():
            meta = ZipInfo(name,(2026,12,30,0,0,0))
            meta.create_system = 0
            z.writestr(meta,items[name],compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(tmp) as z:
        check(z.namelist()==members() and all(z.read(k)==items[k] for k in members()),'archive readback')
    tmp.replace(ARCHIVE)
    manifest = summary.table('file bytes sha256',([k,len(items[k]),sha(items[k])] for k in members()))
    (HERE/'index.csv').write_bytes(manifest)
    (HERE/'records.zip.sha256').write_bytes((sha(ARCHIVE.read_bytes())+'  records.zip\n').encode())
    check(unpacked()==items,'second readback')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument('--pack',action='store_true',help='Rebuild the archive from the local full measurements')
    action.add_argument('--work',action='store_true',help='Review measurements in build/transfer091')
    p.add_argument('--report',type=Path)
    p.add_argument('--unpack',type=Path)
    a = p.parse_args()
    x.parent()
    local = a.pack or a.work
    if local:
        folder = HERE if (HERE/'measure.py').is_file() else WORK/'lab'
        items = {k:(folder/k).read_bytes() for k in SOURCE}
        items.update({'results/'+k+'.csv':(WORK/(k+'.csv')).read_bytes() for k in RAW})
    else:
        items = unpacked()
    data = {k:parse(items['results/'+k+'.csv']) for k in RAW}
    validate(data)
    tables = summary.derived(data)
    check(set(tables)==set(DERIVED),'summary names')
    crosscheck(tables)
    for key,raw in tables.items():
        name = 'results/'+key+'.csv'
        if local:
            (WORK/(key+'.csv')).write_bytes(raw)
            items[name] = raw
        else:
            check(items[name]==raw,'changed table '+key)
    if a.pack:
        pack(items)
    if a.unpack:
        folder = a.unpack.resolve()
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            p.error('Choose a new or empty folder')
        for k in members():
            path = folder/k
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open('xb') as f:
                f.write(items[k])
    if a.report:
        dst = a.report
        if dst.suffix.lower()!='.html' or (dst.exists() and b'<!-- transfer091 -->' not in dst.read_bytes()[:200]):
            p.error('Choose a new HTML file or the previous transfer report')
        dst.parent.mkdir(exist_ok=True,parents=True)
        dst.write_bytes(summary.dashboard(tables,items['report.html'].decode('utf8'),(dst.parent/'compare.html').is_file()))
    print('Verified',sum(map(len,data.values())),'raw observations,',len(tables),'summaries and',len(items),'files.')
    print('fixed transfer / method / RGB SSE % / colored stable edges % / distortion % / losses >0.5%')
    for row in parse(tables['scores']):
        if row['suite']=='portable' and row['group']=='all':
            print(row['mode'],*(f"{float(row[k]):+.3f}" for k in ('sse','high_sse','distortion')),row['worse_half'])


if __name__=='__main__':
    main()
