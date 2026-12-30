"""Validate each student fold and raw record before building a portable archive."""
import argparse
from collections import defaultdict
import io
import math
from pathlib import Path
import sys
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
sys.path.insert(0,str(Path(__file__).resolve().parent))
from spec import (HERE,WORK,d,sha,parse,earlier,SEED,BASE,VARIANTS,MORE,SERIES,SETS,NATIVE,native_key,check_parent)
from spec import FAMILIES,parity_ids,steps_for
import verify as prior
from verify import check,digest,paired
import statistics091 as stats

SOURCE = ['PLAN.md','TEST.md','student.py','signals.py','render.py','ports.py','tryout.py','reviewer.py','overview.html']
BOTH = [f'{a}/{f}' for f in range(1,10) for a in ('fit','local')]
BOTH += [f'{name}/{label}' for name in SETS for label in ('photo','tracks','edges','shaders')]
BOTH += ['parity','checks','failures','timing','limit_synth','limit_stream','limit_reference','limit_lines','limit_segments']
RAW = [stats.prefix(tag)+name for tag in SERIES for name in BOTH]
RAW += ['code/1/budget_code','code/9/budget_code']
RAW += ['signals','native_map','compiled','native_video','ports_smoke','native_time','native_mid','gallery','flat']
RAW += ['practice/set-demo2/held','practice/set-demo2/preview/metrics']
RAW += ['practice/set-check2/held']+[f'practice/set-check2/evaluation-{n}x/{f}' for n in (2,6)
                                      for f in ('held','preview/metrics')]
DERIVED = ['scores','paired','gpu','temporal','synthetic','positions','failures_summary','native','increment']
ZIP = HERE/'records.zip'


def signals(data):
    rows = data['signals']
    original = earlier('samples')
    check(len(rows)==len(original)==642,'capture size')
    check(len({x['kernel'] for x in rows})==1,'capture shader')
    out = []
    for x,r in zip(rows,original):
        check(all(x[k]==r[k] for k in ('item','fold','clip','start','k','seed','device')),'sampling positions')
        check(x['j']==r['index'] and x['n']==r['gap'] and x['source']==r['glyph_sha'],'capture origin')
        check(digest(x['digest']) and digest(x['kernel']) and 0<=int(x['gate'])<=int(x['count'])<=24576,'candidate coverage')
        check(0<=int(x['peak'])<=1 and x['over1']=='0','capture replay')
        out.append(dict(x,gap=x['n'],glyph_sha=x['digest'],glyph_count=x['count']))
    return out


def fit(data,source,tag):
    variants = FAMILIES[tag]
    synth = next(x['hlsl_sha256'] for x in d.earlier('recheck') if x['mode']=='520' and x['table']=='training9b')
    gates = {}
    for f in range(1,10):
        fit = data[f'fit/{f}']
        ids = list(variants)
        train,key = d.training(source,f,2,'glyph')
        teacher = next(x['hlsl_sha256'] for x in earlier(f'fit/{f}-2') if x['mode']=='520')
        check({int(x['fold']) for x in train}==set(range(1,10))-{f},'game split')
        check([int(r['mode']) for r in fit]==ids,'fit inventory')
        for r,m in zip(fit,ids):
            family,soft,h = variants[m]
            size = sum(int(x['glyph_count']) for x in train)
            check((r['kind'],int(r['soft']),int(r['seed']),int(r['fold']))==(family,int(soft),SEED,f),'learning')
            check(int(r['params'])==((57 if h else 13) if family=='X' else (41 if h else 9)),'parameter count')
            check(int(r['steps'])==steps_for(m) and int(r['total'])==size,'training size')
            check(r['source']==key and all(digest(r[k]) for k in ('json','score')),'training hashes')
            check(r['teacher_s']==synth and r['teacher_r']==teacher,'teacher origin')
            check(float(r['seconds'])>0 and 0<int(r['active'])<=size,'fit count')
        local = paired(data[f'local/{f}'],'fold gap',ids,'candidates before teacher')
        check(set(local)=={(str(f),str(n)) for n in (2,6)},'testing gaps')
        for (_,n),items in local.items():
            rows = [r for r in source if int(r['fold'])==f and r['gap']==n]
            size = sum(int(r['glyph_count']) for r in rows)
            for m,x in items.items():
                check(size==int(x['candidates']) and 0<=int(x['changed'])<=int(x['active'])<=size,'held active')
                if variants[m][0]=='C':
                    check(int(x['active'])==size,'central inputs')
                else:
                    check(int(x['active'])==gates.setdefault((f,n),int(x['active'])),'activation gate')
                    if tag!='main':
                        check(int(x['active'])==sum(int(r['gate']) for r in rows),'new sources')
                check(0<=float(x['peak'])<=255 and all(0<=float(x[k])<math.inf for k in
                      ('before','teacher','after','harm')),'finite held-out error')
                check(float(x['harm'])+1e-5>=float(x['after'])-float(x['before']),'harm')
    for f in range(1,10):
        for x in data[f'fit/{f}']:
            count = sum(gates[g,'2'] for g in range(1,10) if g!=f)
            check(int(x['active'])==(int(x['total']) if x['kind']=='C' else count),'no test candidates')


def reference(name):
    return {'fast':'limit_fast','middle':'limit_mid','reg':'limit_reg','radeon':'limit_amd'}[name]


def suite(data,name,ids,known,photos=None):
    games = {c:f for f,_,c,*_ in d.windows()}
    p = paired(data[name+'/photo'],'clip start n k',ids,'true_edges')
    e = paired(data[name+'/edges'],'clip start n k',ids,'stable moving high')
    t = paired(data[name+'/tracks'],'clip start n',ids,'count common steps neighbours')
    shaders = paired(data[name+'/shaders'],'fold',ids,'device')
    expected = {(c,str(s if z==6 else s+j),str(n)) for _,_,c,s,z,_ in d.windows() for n,j in d.cases(name,z)}
    check(set(t)==expected and set(p)==set(e)=={(*k,str(j)) for k in expected for j in range(1,int(k[2]))},name)
    check(set(shaders)=={(str(games[q[0]]),) for q in expected},'fold coverage')
    baseline = set()
    for sub in (name,reference(name)):
        for r in earlier(sub+'/photo'):
            m = int(r['mode'])
            if m not in ids:
                continue
            baseline.add(m)
            key = tuple(r[k] for k in ('clip','start','n','k'))
            check(all(r[k]==p[key][m][k] for k in ('sse','border','missing','extra','generated','true_edges')),('control',name,key,m))
    check(baseline==set(ids)&set(BASE),'baseline coverage')
    for (f,),rows in shaders.items():
        for m,row in rows.items():
            k = (0 if m<20000 else int(f),m)
            check(digest(row['digest']) and known.setdefault(k,row['digest'])==row['digest'],'same shader')
            check(row['device'].startswith('AMD' if name=='radeon' else 'NVIDIA'),'adapter')
    for key,block in p.items():
        for m,x in block.items():
            edge = e[key][m]
            check(0<=int(x['border'])<=int(x['sse']) and 0<=int(x['missing'])<=int(x['true_edges']),'RGB')
            check(0<=int(edge['high_sse'])<=int(edge['stable_sse'])<=int(x['sse'])-int(edge['moving_sse']),'edge subsets')
            if photos is not None and m in photos[name][key]:
                check(x==photos[name][key][m],'matched measurements')
    for r in data[name+'/tracks']:
        check(0<=int(r['common'])<=int(r['valid'])<=int(r['count']) and float(r['distortion'])>=0,'track counts')
    return p


def adapters(data,ids,known,tag):
    devices = {r['device'] for r in earlier('checks')}
    todo = {(device,f,m,n) for device in devices for f in (1,9) for m in ids for n in range(2,7)}
    for x in data['checks']:
        f,m = int(x['fold']),int(x['mode'])
        todo.remove((x['device'],f,m,int(x['n'])))
        check(x['digest']==known[0 if m<20000 else f,m],'check source')
        check(all(int(x[k])==0 for k in ('still','mid','reset')) and 0<=int(x['reverse'])<=1,'invariant')
    check(not todo,'invariants')
    probe_ids = parity_ids(tag)
    todo = {(c,f,m,seed) for c in devices for f in (1,9) for m in probe_ids for seed in (761001,761002,761003)}
    for r in data['parity']:
        todo.remove((r['device'],int(r['fold']),int(r['mode']),int(r['seed'])))
        check(0<=int(r['active'])<=int(r['total'])<=32768 and 0<=float(r['max'])<1e-4 and r['over1']=='0','parity')
    check(not todo,'coverage of parity')
    folds = {(c,b):f for _,f,c,b,*_ in d.native_sets()}
    timed = {(c,clip,b,i,m) for c in devices for clip,b in d.roster() for i in range(2*len(ids)) for m in ids}
    for x in data['timing']:
        clip,b = x['clip'],int(x['start'])
        timed.remove((x['device'],clip,b,int(x['rep']),int(x['mode'])))
        check(x['n']=='6' and int(x['fold'])==folds[clip,b],'timing roster')
        flow,fusion,total = [float(x[k]) for k in ('flow','fusion','total')]
        check(0<min(flow,fusion)<=max(flow,fusion)<math.inf and math.isclose(flow+fusion,total),'timestamp')
    check(not timed,'timed combinations')

def synthetic(data,ids):
    index = paired(data['limit_synth'],'fold seed',ids,'n k sha256 n_background n_core n_fringe n_moving n_fade')
    check(set(index)=={(str(i//16+1),str(751000+i)) for i in range(144)},'synthetic seeds')
    for x in earlier('limit_synth'):
        m = int(x['mode'])
        if m in ids:
            row = index[x['fold'],x['seed']][m]
            check(x==row,('synthetic control',m,x['seed']))
    for x in data['limit_synth']:
        check(sum(int(x[k]) for k in ('background','core','fringe','moving','fade'))==int(x['sse']),'layer sum')


def cases(rows,ids,locations,photos,known):
    record = paired(rows,'case',ids,'fold clip start j n k')
    check(len(record)==len(locations),'case count')
    previous = {int(x['case']):x for x in earlier('casebook')}
    for i,f,c,b,j,n,k in locations:
        values = record[str(i),]
        suite = {1:'middle',2:'reg'}.get(i,'fast')
        pos = c,str(b if suite=='fast' else b+j),str(n),str(k)
        for m,x in values.items():
            check(tuple(x[h] for h in ('fold','clip','start','j','n','k'))==tuple(map(str,(f,c,b,j,n,k))),'case identity')
            left,top = (x['col'],x['row']) if 'col' in x else (x['left'],x['top'])
            check(0<=int(left)<=1536 and 0<=int(top)<=864,'crop position')
            check(x['full']==photos[suite][pos][m]['sse'] and 0<=int(x['roi'])<=int(x['full']),'case replay')
            if i<=2:
                check(left==previous[i]['left'] and top==previous[i]['top'],'fixed position')
            check(known.setdefault((i,m),x['roi'])==x['roi'],'repeat region')
            if 'peak' in x:
                check(0<=int(x['peak'])<=255 and 0<=int(x['changed'])<=1920*1080,'change bounds')


def flat(rows,photos):
    roster = {(x['device'],c,b,k,m) for x in earlier('checks') for c,b in d.roster() for k in range(1,6)
              for m in (30010,30011)}
    for r in rows:
        dev = r['device']
        m = int(r['mode'])
        roster.remove((dev,r['clip'],int(r['start']),int(r['k']),m))
        name = 'fast' if dev.startswith('NVIDIA') else 'radeon'
        pos = r['clip'],r['start'],'6',r['k']
        check(r['sse']==photos[name][pos][m]['sse'] and int(r['peer'])==m-4,'flat shader')
        check(0<=int(r['over1'])<=int(r['changed'])<=1920*1080 and 0<=int(r['peak'])<=255,'pixel range')
    check(not roster,'flat coverage')


def native(data,known,photos):
    sources = {}
    selected = list(d.native_sets())
    folds = {t[1] for t in selected}
    cards = {(r['api'],r['index']):r['device'] for r in earlier('ports_smoke')}
    check(len(folds)==5 and len(cards)==4,'native roster')
    inventory = {(fold,m) for fold in folds for m in NATIVE if m}
    for x in data['native_map']:
        fold,m,key = map(int,(x['fold'],x['mode'],x['key']))
        inventory.remove((fold,m))
        check(native_key(fold,m)==key and x['d3d11_sha']==known[fold if m>=20000 else 0,m],'native input')
        slot = 1000 if m==1000 else key%1000
        check(digest(x['hlsl_sha']) and sources.setdefault(slot,x['hlsl_sha'])==x['hlsl_sha'],'native HLSL')
    check(not inventory and sources[1000]==known[0,1000],'mapped native shaders')
    kernels = {(slot,role,fmt) for slot in sources for fmt in ('spv','dxil') for role in
               (['refine105'] if slot==1000 else [f'select{slot}_{s}' for s in ('flow','paired','single')])}
    for x in data['compiled']:
        slot = int(x['mode'])
        kernels.remove((slot,x['shader'],x['format']))
        check(sources[slot]==x['hlsl_sha256'] and digest(x['binary_sha256']) and int(x['bytes'])>0,'native binary')
    check(not kernels,'compiled coverage')
    checks = {(a,c,native_key(min(folds),m)) for a,c in cards for m in NATIVE}
    for x in data['ports_smoke']:
        a,c = x['api'],x['index']
        checks.remove((a,c,int(x['mode'])))
        check(x['device']==cards[a,c] and all(x[k]=='0' for k in ('baseline_changed','still','cut','mid')),'native checks')
        check((int(x['changed'])>0)==(int(x['mode'])!=0),'enabled')
    check(not checks,'native checks coverage')
    expected = {(a,h,s,f,c,b,j,n,k,m):q for a,h in cards for s,f,c,b,j,n,q in selected for k in range(1,n) for m in NATIVE}
    def index(x):
        return tuple(x[k] for k in ('api','card','clip','start','mode'))+(x.get('k',''),x.get('n',''))
    previous = {index(x):x for x in earlier('native_video')}
    peers = {}
    for x in data['native_video']:
        a,h,s,c = x['api'],x['card'],x['set'],x['clip']
        f,b,j,n,k,m = (int(x[z]) for z in ('fold','start','j','n','k','mode'))
        q = expected.pop((a,h,s,f,c,b,j,n,k,m))
        check(x['device']==cards[a,h] and int(x['key'])==native_key(f,m),'native video key')
        check(bool(x['crop_sse'])==(q==k),'native region')
        check(0<=int(x['over32'])<=int(x['over8'])<=int(x['over1'])<=1920*1080 and
              0<=int(x['peak'])<=255 and int(x['abs_sum'])>=int(x['peak']),'native pixels')
        if index(x) in previous:
            check(all(previous[index(x)][z]==x[z] for z in ('sse','border','d3d11_sse','crop_sse')),'native replay')
        check(peers.setdefault((h,s,c,b,k,m),x['d3d11_sse'])==x['d3d11_sse'],'native shared reference')
        if h=='1' or s in ('six','0'):
            key = {'1':'middle','2':'reg'}.get(s,'fast' if h=='1' else 'radeon')
            p = c,str(b if s in ('six','0') else b+j),str(n),str(k)
            check(photos[key][p][m]['sse']==x['d3d11_sse'],'native shared D3D11')
    check(not expected,'native images')
    previous = {index(x):x for x in earlier('native_mid')}
    for name in ('native_time','native_mid'):
        reps = range(40) if name=='native_time' else [-1]
        todo = {(a,h,f,c,b,m,i) for a,h in cards for s,f,c,b,*_ in selected if s=='six' for m in NATIVE for i in reps}
        for x in data[name]:
            a,h,c = x['api'],x['card'],x['clip']
            f,m,b,i = int(x['fold']),int(x['mode']),int(x['start']),int(x.get('rep','-1'))
            todo.remove((a,h,f,c,b,m,i))
            check(x['device']==cards[a,h] and int(x['key'])==native_key(f,m),'native timing key')
            if i>=0:
                check(x['side']==('stock' if i%4 in (1,2) else 'lab') and 0<float(x['total'])<math.inf,'ABBA')
            elif index(x) in previous:
                check(previous[index(x)]['sse']==x['sse'],'native middle replay')
        check(not todo,'native timings')

def demo(data):
    ids = (0,1000,1149,31010,31011,30006,30007,31004)
    held = paired(data['practice/set-demo2/held'],'group n k',ids,'pixels')
    check(set(held)=={(str(i),'2','1') for i in range(6)},'demo clips')
    example = data['practice/set-demo2/preview/metrics']
    check(len(example)==len(ids) and {int(r['mode']) for r in example}==set(ids),'preview inventory')
    check(all(x['sse']==held['0','2','1'][int(x['mode'])]['sse'] for x in example),'demo measurements')

    prefix = 'practice/set-check2/'
    modes = (0,1000,1149,31012,32013,31010,32011,31004,30006,30007)
    for n in (2,6):
        path = prefix+f'evaluation-{n}x/'
        measured = paired(data[path+'held'],'group n k',modes,'pixels')
        check(set(measured)=={(str(i),str(n),str(k)) for i in range(6) for k in range(1,n)},'reuse coverage')
        if n==2:
            check(data[prefix+'held']==data[path+'held'],'reloaded weights')
            check(all(held[k][m]==measured[k][m] for k in held for m in set(ids)&set(modes)),'image folder reproduction')
        preview_ids = (0,modes[3],*modes[1:3],*modes[4:])
        first = paired(data[path+'preview/metrics'],'n k',preview_ids,'')
        check(set(first)=={(str(n),str(k)) for k in range(1,n)},'evaluation phases')
        for key,items in first.items():
            for m,x in items.items():
                row = measured[('0',*key)][m]
                check(x['sse']==row['sse'] and math.isclose(float(x['mae']),int(row['mae'])/(3*int(row['pixels']))),
                      'reused reference preview')


def audit(data):
    from spec import GALLERY,selected
    prior.require_prior()
    demo(data)
    modes = tuple(dict.fromkeys(m for ids in SERIES.values() for m in ids))
    for fold in (1,9):
        code = data[f'code/{fold}/budget_code']
        check([(int(x['mode']),x['phase']) for x in code]==[(m,t) for m in modes for t in ('compose','composeAt')],'DXBC inventory')
        check(all(digest(x['sha256']) and int(x['slots'])>0 and int(x['bytes'])>0 and int(x['new_warnings'])==0 for x in code),'DXBC compilation')
    corrected = signals(data)
    photos,known,rois = {},{},{}
    tests = [(int(s),*row) for s,*row in d.native_sets() if s!='six']
    for tag,ids in SERIES.items():
        cur = stats.subset(data,tag)
        fit(cur,earlier('samples') if tag=='main' else corrected,tag)
        synthetic(cur,ids)
        prior.audit_motion(cur,'limit_',ids)
        for name in SETS:
            results = suite(cur,name,ids,known,photos if photos.get(name) else None)
            if name not in photos:
                photos[name] = results
            else:
                for key,items in results.items():
                    photos[name][key].update(items)
        cases(cur['failures'],ids,tests,photos,rois)
        adapters(cur,ids,known,tag)
    flat(data['flat'],photos)
    cases(data['gallery'],GALLERY,list(selected(data['extra/fast/photo'])),photos,rois)
    native(data,known,photos)


def crosscheck(tables):
    scores = {(r['series'],r['suite'],int(r['mode'])):r for r in parse(tables['scores']) if r['game']=='all'}
    gpu = {(r['series'],r['device'].split()[0],int(r['mode'])):r for r in parse(tables['gpu']) if r['clip']=='all'}
    rows = parse(tables['increment'])
    todo = {(tag,name,m,b) for tag,ids in SERIES.items() for name in SETS for m in ids for b in ids}
    check(len(rows)==len(todo)==4800,'direct comparisons')
    signed = {}
    for r in rows:
        a,n,m,b = r['series'],r['suite'],int(r['mode']),int(r['peer'])
        todo.remove((a,n,m,b))
        chip = 'AMD' if n=='radeon' else 'NVIDIA'
        record = scores[a,n,m]
        cmp = gpu[a,chip,m]
        delta = float(r['paired_ms'])
        check(float(r['p95_delta'])>=delta and r['frames']==record['frames'],'comparison aggregation')
        if m==b:
            check(delta==0 and r['worse_half']=='0' and float(r['sse'])==0,'self pair')
        if b==0:
            check(r['paired_ms']==cmp['cost'] and r['p95_delta']==cmp['p95_delta'],'paired cost baseline')
            check(all(record[k]==r[k] for k in ('sse','distortion','high_sse','missing','improved','worst','worse_half')),
                  'comparison baseline')
        if b==1149:
            check(r['paired_ms']==cmp['vs_fixed'],'fixed reference cost')
        signed[a,n,m,b] = delta
    check(not todo and all(abs(v+signed[a,n,b,m])<1e-8 for (a,n,m,b),v in signed.items()),'reversed cost')


def members():
    return SOURCE+['results/'+key+'.csv' for key in RAW+DERIVED]


def unpacked():
    check_parent()
    raw = ZIP.read_bytes()
    check((HERE/'records.zip.sha256').read_text().split()==[sha(raw),'records.zip'],'zip hash')
    manifest = parse((HERE/'index.csv').read_bytes())
    with ZipFile(io.BytesIO(raw)) as z:
        check(members()==z.namelist()==[r['file'] for r in manifest],'file inventory')
        items = {n:z.read(n) for n in members()}
    for r in manifest:
        blob = items[r['file']]
        check(len(blob)==int(r['bytes']) and sha(blob)==r['sha256'],r['file'])
    return items


def pack(items):
    check(set(items)==set(members()),'package files')
    tmp = ZIP.with_suffix('.zip.new')
    with ZipFile(tmp,'w') as z:
        for n in members():
            item = ZipInfo(n,(2026,12,30,0,0,0))
            item.create_system = 0
            z.writestr(item,items[n],compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(tmp) as z:
        check(z.namelist()==members() and all(z.read(n)==items[n] for n in members()),'zip readback')
    tmp.replace(ZIP)
    manifest = stats.table('file bytes sha256',([n,len(items[n]),sha(items[n])] for n in members()))
    (HERE/'index.csv').write_bytes(manifest)
    (HERE/'records.zip.sha256').write_bytes((sha(ZIP.read_bytes())+'  records.zip\n').encode())
    check(unpacked()==items,'second readback')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--work',action='store_true',help='Validate a full local run')
    group.add_argument('--pack',action='store_true',help='Replace this archive from a full checked run')
    parser.add_argument('--unpack',type=Path,help='Extract into an empty folder')
    parser.add_argument('--report',type=Path,help='Create a standalone HTML report')
    args = parser.parse_args()
    check_parent()
    if args.work or args.pack:
        folder = HERE if (HERE/'student.py').is_file() else WORK/'lab'
        items = {k:(folder/k).read_bytes() for k in SOURCE}
        items.update({'results/'+k+'.csv':(WORK/(k+'.csv')).read_bytes() for k in RAW})
    else:
        items = unpacked()
    data = {k:parse(items['results/'+k+'.csv']) for k in RAW}
    audit(data)
    tables = stats.derived(data)
    check(set(tables)==set(DERIVED),'summary inventory')
    crosscheck(tables)
    for k,b in tables.items():
        path = 'results/'+k+'.csv'
        if args.work or args.pack:
            (WORK/(k+'.csv')).write_bytes(b)
            items[path] = b
        else:
            check(items[path]==b,'different summary '+k)
    if args.pack:
        pack(items)
    if args.unpack:
        dest = args.unpack.resolve()
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
            parser.error('Use a new or empty folder')
        for k in members():
            file = dest/k
            file.parent.mkdir(exist_ok=True,parents=True)
            with file.open('xb') as f:
                f.write(items[k])
    if args.report:
        page = args.report
        dest = page.parent
        if page.suffix.lower()!='.html' or (page.exists() and b'<!-- student091 -->' not in page.read_bytes()[:200]):
            parser.error('Use a new HTML file or the previous student report')
        dest.mkdir(exist_ok=True,parents=True)
        html = stats.dashboard(tables,items['overview.html'].decode('utf8'),(dest/'compare.html').is_file(),
                               (dest/'practice/set-demo2/preview/pair.html').is_file())
        page.write_bytes(html)
    print('Checked',sum(len(a) for a in data.values()),'observations,',len(DERIVED),'summaries and',len(members()),'files.')
    print('series / mode / fast RGB SSE % / distortion % / worst frame %')
    for r in parse(tables['scores']):
        if r['suite']=='fast' and r['game']=='all':
            print(r['series'],r['mode'],*['%+.3f'%float(r[k]) for k in ('sse','distortion','worst')])


if __name__=='__main__':
    main()
