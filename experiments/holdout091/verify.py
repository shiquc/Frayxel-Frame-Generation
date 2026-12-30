"""Audit the game split, model provenance, paired measurements and results archive."""
import argparse
from collections import defaultdict
import io
import math
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0,str(Path(__file__).resolve().parent))
from design import (HERE, WORK, PREVIOUS, ALL, TIMED, HEADS, CONTROLS, GROUPS, MOTION,
                    SEED, SELECTION, SCHEMES, INITIAL, FOLLOW, LIMITS, ERROR_CASES, CASE_MODES, CASE_PEERS, intervals, shape, cases,
                    training, table, sha, earlier, windows, native_sets, native_key, NATIVE)
import report

ARCHIVE = HERE/'records.zip'
SOURCE = ['PLAN.md','TEST.md','study.py','balance.py','limits.py','trial.py','casebook.py','portable.py','cases.html','dashboard.html']
FIT = [f'fit/{fold}-{n}' for fold in range(1,10) for n in (2,6)]
RAW = ['frames','samples',*FIT,'checks','timing','review','reference','stream','lines','segments']
RAW += [f'balance/{i}-{name}' for i in range(1,10) for name in ('mix','fit','test')]
RAW += ['limit_samples','limit_cases','limit_synth','casebook','practice/set-example2/held','practice/set-example2/preview/metrics']
RAW += ['limit_checks','limit_time','limit_reference','limit_stream','limit_segments','limit_lines']
RAW += ['compiled','native_map','ports_smoke','native_video','native_time','native_mid']
RAW += [group+'/'+k for group in GROUPS for k in ('photo','edges','tracks','shaders')]
DERIVED = ['scores','paired','gpu','temporal','sampling','safety','native','scenes']
PRIOR = '686e763fa8a1a8fedf37cb8d435dbbaf6ce966305cec30262ce7fccd17af6b33'


def check(test, why):
    if not test:
        raise ValueError(why)


def digest(value):
    return len(value)==64 and not (set(value)-set('0123456789abcdef'))


def paired(rows,fields,ids,constant=''):
    out = defaultdict(dict)
    for r in rows:
        tag = tuple(r[k] for k in fields.split())
        m = int(r['mode'])
        check(m not in out[tag],('repeated',tag,m))
        out[tag][m] = r
    for key,group in out.items():
        check(list(group)==list(ids),('expected paired mode order',key))
        for k in constant.split():
            check(len({r[k] for r in group.values()})==1,('inconsistent',key,k))
    return out


def audit_training(d):
    registered = list(windows())
    check(len(registered)==72 and len({x[1] for x in registered})==9,'nine games')
    games = {x[2]:x[0] for x in registered}
    check(len(games)==21,'recordings')
    known = {}
    expected = [(str(f),title,c,str(s),str(n),h,str(i))
                for f,title,c,s,n,h in registered for i in range(n+1)]
    check(len(d['frames'])==len(expected),'frame count')
    for row,tag in zip(d['frames'],expected):
        check(tuple(row[k] for k in 'fold game clip start span window index'.split())==tag,tag)
        h = row['digest']
        check(digest(h) and known.setdefault(h,tag[0])==tag[0],'identical frame in two folds')
    expected = []
    for n in (2,6):
        i = 0
        for f,_,c,s,w,_ in registered:
            for j in intervals(w,n):
                for k in range(1,n):
                    expected.append((len(expected),f,c,s,w,j,n,k,726000+i*7+k))
                i += 1
    check(len(expected)==len(d['samples'])==642,'sampling')
    for x,tag in zip(d['samples'],expected):
        check(tuple(x[k] for k in 'item fold clip start span index gap k seed'.split())==tuple(map(str,tag)),tag)
        for kind in ('focus','glyph'):
            check(0<=int(x[kind+'_count'])<=(49152 if kind=='focus' else 24576) and
                  digest(x[kind+'_sha']),('samples',tag,kind))
    refs = {r['mode']:r for k in ('training4','training5','training9','training9b') for r in earlier(k)}
    for f in range(1,10):
        for n in (2,6):
            fit = d[f'fit/{f}-{n}']
            check(tuple(int(r['mode']) for r in fit)==HEADS,('head coverage',f,n))
            for item in fit:
                m = int(item['mode'])
                kind = 'glyph' if m in (520,514) else 'focus'
                check((int(item['fold']),int(item['gap']),item['kind'])==(f,n,kind),'split in fit')
                chosen,stamp = training(d['samples'],f,n,kind)
                check(int(item['observations'])==len(chosen) and item['source']==stamp and
                      all(games[v['clip']]!=f for v in chosen),'held-out data in training')
                check(0<int(item['samples'])<=sum(int(r[kind+'_count']) for r in chosen),'sample count')
                for key in 'family width objective inputs parameters steps'.split():
                    check(item[key]==refs[str(m)][key],('model',key,m))
                check(int(item['seed'])==SEED and float(item['fit_s'])>0,'optimization')
                check(all(digest(item[k]) for k in ('json_sha256','hlsl_sha256')),'weight export')
    return games


def audit_group(d,name,ids,games,known):
    photo = paired(d[name+'/photo'],'clip start n k',ids,'true_edges')
    track = paired(d[name+'/tracks'],'clip start n',ids,'count common steps neighbours')
    edges = paired(d[name+'/edges'],'clip start n k',ids,'stable moving high')
    kernels = paired(d[name+'/shaders'],'fold',ids,'device')
    tags = {(c,str(s if span==6 else s+j),str(n))
            for _,_,c,s,span,_ in windows() for n,j in cases(name,span)}
    check(set(track)==tags,('trajectory coverage',name))
    check(set(edges)==set(photo)=={(*k,str(i)) for k in tags for i in range(1,int(k[2]))},name)
    check(set(kernels)=={(str(games[k[0]]),) for k in tags},('compiled folds',name))
    for (fold,),items in kernels.items():
        for m,x in items.items():
            key = (0 if m in CONTROLS else int(fold),m)
            h = x['digest']
            check(int(x['shape'])==shape(m) and digest(h) and known.setdefault(key,h)==h,('shader',key))
    # Compare all reused fixed and synthetic controls, frame by frame, to the frozen earlier measurements.
    refs = {'fast':['rapid','budget_fast','glyph_video'],'radeon':['amd','budget_amd','glyph_amd'],
            'reg':['reg','glyph_reg'],'middle':['midpoint','budget_mid','glyph_mid'],
            'ratio_fast':['glyph_video'],'ratio_mid':['glyph_mid'],
            'limit_fast':['budget_fast'],'limit_mid':['budget_mid'],'limit_reg':['reg','glyph_reg'],
            'limit_amd':['budget_amd']}[name]
    seen = set()
    for peer in refs:
        for x in earlier(peer+'/photo'):
            m = int(x['mode'])
            if m not in ids:
                continue
            seen.add(m)
            key = tuple(x[k] for k in 'clip start n k'.split())
            item = photo[key][m]
            for k in 'sse border true_edges missing generated extra'.split():
                check(x[k]==item[k],('synthetic control',peer,m,key,k))
        if name in ('middle','ratio_mid','limit_mid'):
            for x in earlier(peer+'/edges'):
                m = int(x['mode'])
                if m not in ids:
                    continue
                item = edges[x['clip'],x['start'],'2','1'][m]
                for k in 'stable stable_sse moving moving_sse abs_error laplace'.split():
                    check(x[k]==item[k],('reference subset',m,k))
    want = {0,1177,1526,1527} if name.startswith('ratio') else {0,1000,1149,1177}
    check(want<=seen,('fixed controls missing',name))
    if name.startswith(('ratio','limit')):
        peer = {'fast':'fast','mid':'middle','reg':'reg','amd':'radeon'}[name.split('_')[1]]
        for x in d[peer+'/photo']:
            m = int(x['mode'])
            if m not in ids:
                continue
            key = tuple(x[k] for k in 'clip start n k'.split())
            check(all(x[k]==photo[key][m][k] for k in 'sse border true_edges missing generated extra'.split()),
                  ('replay',name,key,m))
    for key,values in edges.items():
        for m,x in values.items():
            check(0<=int(x['high'])<=int(x['stable']) and 0<=int(x['high_sse'])<=int(x['stable_sse']),
                  ('chroma',name,m))
            check(0<=int(x['stable_sse'])+int(x['moving_sse'])<=int(photo[key][m]['sse']),'edge masks')
    for x in d[name+'/tracks']:
        check(0<=int(x['common'])<=int(x['valid'])<=int(x['count']),'track counts')
        check(float(x['distortion'])>=0 and float(x['acceleration'])>=0,'tracks')
    return photo


def audit_motion(d,prefix,ids):
    for name,n in [('reference',2),('stream',6)]:
        table = paired(d[prefix+name],'clip start frame n',ids,'moving common pairs')
        check(set(table)=={(c,str(s),str(j),str(n)) for _,_,c,s,span,_ in windows() if span==12
                           for j in (2,4,6,8,10)},('motion coverage',name))
        for x in d[prefix+name]:
            check(0<=int(x['common'])<=int(x['valid'])<=int(x['moving']),('tracking',name))
            check(0<=int(x['over3'])<=int(x['over1'])<=int(x['common'])*n,('acceleration',name))
            check(float(x['total'])>=float(x['seam'])>=0 and float(x['relative'])>=0,name)
    lines = paired(d[prefix+'lines'],'clip start span n',ids,'selected shared')
    check(set(lines)=={(c,str(s),str(span),str(n)) for _,_,c,s,span,_ in windows()
                       for n in (2,4,6)},'line coverage')
    segments = defaultdict(list)
    for x in d[prefix+'segments']:
        key = tuple(x[k] for k in ('clip','start','span','n'))
        check(key in lines,('unknown segment',key))
        segments[key].append(x)
    for key,group in lines.items():
        items = segments[key]
        for m,x in group.items():
            check(len(items)==int(x['shared'])<=int(x['valid'])<=int(x['selected']),'shared segments')
            bends = [float(i['m'+str(m)]) for i in items]
            check(math.isclose(sum(bends),float(x['bend']),abs_tol=1e-8),'line RMS')
            check(sum(b>.5 for b in bends)==int(x['overhalf']),'line threshold')


def audit_devices(d,games,known,follow):
    ids = FOLLOW if follow else ALL
    timing = FOLLOW if follow else TIMED
    checks = d['limit_checks' if follow else 'checks']
    # Per-model order has the factor varying fastest here.
    keyed = {(x['device'],int(x['fold']),int(x['n']),int(x['mode'])):x for x in checks}
    devices = {x['device'] for x in checks}
    expected = {(a,f,n,m) for a in devices for f in (1,9) for n in range(2,7) for m in ids}
    check(len(devices)==2 and len(checks)==len(expected) and set(keyed)==expected,'checks')
    for (_,fold,n,m),x in keyed.items():
        check(x['digest']==known[0 if m in CONTROLS else fold,m],'shader consistency')
        check(all(int(x[k])==0 for k in ('still','mid','reset')) and int(x['reverse'])<=1,'invariance')
    seen = set()
    ref = {(x['clip'],x['start']) for x in earlier('matched')}
    for x in d['limit_time' if follow else 'timing']:
        key = (x['device'],x['clip'],x['start'],int(x['rep']),int(x['mode']))
        check(key not in seen and games[x['clip']]==int(x['fold']) and x['n']=='6','timing key')
        seen.add(key)
        flow,fusion,total = (float(x[k]) for k in ('flow','fusion','total'))
        check(min(flow,fusion)>0 and math.isclose(total,flow+fusion),'GPU times')
    check(len(ref)==6 and seen=={(a,c,s,r,m) for a in devices for c,s in ref
                               for r in range(2*len(timing)) for m in timing},'timing coverage')


def audit_balance(d):
    counts = defaultdict(int)
    for r in d['samples']:
        counts[int(r['fold']),int(r['gap'])] += int(r['glyph_count'])
    pool = sum(int(r['count']) for r in earlier('glyph'))
    for fold in range(1,10):
        fit = d[f'balance/{fold}-fit']
        trial = d[f'balance/{fold}-test']
        mix = d[f'balance/{fold}-mix']
        size = sum(counts[g,2] for g in range(1,10) if g!=fold)
        match = {r['mode']:r for r in d[f'fit/{fold}-2']}
        check(len(mix)==36 and len(fit)==24 and len(trial)==52,'resampling design')
        for scheme in SCHEMES:
            samples = [r for r in mix if r['scheme']==scheme]
            check({int(r['game']) for r in samples}==set(range(10))-{fold},'resampling leak')
            check(sum(int(r['taken']) for r in samples)==size,'resampling size')
            for key in ('index_sha','training_sha'):
                check(len({r[key] for r in samples})==1 and digest(samples[0][key]),'resampling hash')
            games = [x for x in samples if x['game']!='0']
            denom = sum(math.sqrt(int(x['available'])) for x in games)
            for x in samples:
                g,total,taken = int(x['game']),int(x['available']),int(x['taken'])
                check(int(x['fold'])==fold and total==(counts[g,2] if g else pool),'source size')
                if g==0:
                    check(taken==(size-size//2 if scheme=='blend' else 0),'synthetic ratio')
                elif scheme=='pixel':
                    check(taken==total,'natural representation')
                else:
                    expected = size*math.sqrt(total)/denom if scheme=='sqrt' else (size//2 if scheme=='blend' else size)/8
                    check(abs(taken-expected)<1,'draws by game')
        models = {(r['scheme'],int(r['head']),int(r['seed'])) for r in fit}
        check(models=={(s,h,i) for s in SCHEMES for h in (520,514) for i in INITIAL},'fit matrix')
        for r in fit:
            check(int(r['fold'])==fold and int(r['samples'])==size and float(r['fit_s'])>0 and
                  r['steps']==match[r['head']]['steps'],'repeated fit')
            for k in ('json_sha256','hlsl_sha256'):
                check(digest(r[k]),'missing weight provenance')
                if r['scheme']=='pixel' and int(r['seed'])==SEED:
                    check(r[k]==match[r['head']][k],'non-deterministic fit')
        models |= {('procedural',h,SEED) for h in (520,514)}
        keys = {(r['scheme'],int(r['head']),int(r['seed']),int(r['gap'])) for r in trial}
        check(keys=={(*tag,n) for tag in models for n in (2,6)},'evaluation matrix')
        for n in (2,6):
            held = [r for r in trial if int(r['gap'])==n]
            check(len({r['before'] for r in held})==1,'mismatched sample population')
            for x in held:
                total = int(x['samples'])
                check(int(x['fold'])==fold and total==counts[fold,n],'held-out count')
                check(0<=float(x['gain'])<=total and 0<=int(x['worse'])+int(x['better'])<=total,'activation')
                check(float(x['before'])>0 and float(x['after'])>=0 and float(x['harm'])>=0,'sample error')


def audit_limits(d,photos):
    active = tuple(m for m in LIMITS if m>=20000)
    rows = paired(d['limit_samples'],'fold gap',active,'samples before')
    check(set(rows)=={(str(f),str(g)) for f in range(1,10) for g in (2,6)},'local limit diagnostics')
    for (fold,gap),table in rows.items():
        samples = sum(int(x['glyph_count']) for x in d['samples'] if x['fold']==fold and x['gap']==gap)
        for m,x in table.items():
            check(samples==int(x['samples']) and 0<=int(x['improved'])+int(x['hurt'])<=samples,'local gates')
            cap = 16 if m in (20006,20007) else 32 if m in (20008,20009) else 255
            check(0<=float(x['max_change'])<=cap+.0001 and float(x['before'])>0 and
                  float(x['after'])>=0 and float(x['positive'])>=0,'gate bound')
    hard = paired(d['limit_cases'],'suite clip start n k',LIMITS,'fold')
    check(set(hard)=={tuple(map(str,k)) for k in ERROR_CASES},'fixed failure cases')
    for tag,table in hard.items():
        key = {'fast':'limit_fast','middle':'limit_mid','reg':'limit_reg'}[tag[0]]
        for m,x in table.items():
            ref = photos[key][tag[1:]][m]
            check(x['sse']==ref['sse'] and x['border']==ref['border'],'replay failure')
            check(0<=int(x['over24'])<=int(x['over8'])<=int(x['changed'])<=1920*1080,'affected pixels')
    items = paired(d['casebook'],'case',CASE_MODES,'clip start n k fold peer left top base_sse')
    check(set(items)=={('0',),('1',),('2',)},'casebook')
    for i,(suite,clip,start,n,k) in enumerate(ERROR_CASES):
        sel = items[str(i),]
        for m,x in sel.items():
            key = tuple(x[h] for h in 'clip start n k'.split())
            check(key==(clip,str(start),str(n),str(k)) and int(x['peer'])==CASE_PEERS[i],'known case')
            check(0<=int(x['left'])<=1536 and 0<=int(x['top'])<=864,'crop bounds')
            held = photos[x['group']][key]
            check(x['full_sse']==held[m]['sse'] and x['base_sse']==held[0]['sse'] and
                  0<=int(x['crop_sse'])<=int(x['full_sse']),'casebook totals')
    demo = d['practice/set-example2/held']
    demo_ids = (0,1000,1149,20014,20000,20002,20003,20007,20013)
    block = paired(demo,'group n k',demo_ids,'pixels')
    check(set(block)=={(str(i),'2','1') for i in range(6)},'practice set')
    preview = d['practice/set-example2/preview/metrics']
    check(len(preview)==len(demo_ids) and {int(x['mode']) for x in preview}==set(demo_ids) and all(x['sse']==block['0','2','1'][int(x['mode'])]['sse']
          for x in preview),'preview residuals')
    z = paired(d['limit_synth'],'fold seed',LIMITS,'sha256 n k n_background n_core n_fringe n_moving n_fade')
    check(set(z)=={(str(i//16+1),str(751000+i)) for i in range(144)},'artificial split')
    hashes = set()
    for key,table in z.items():
        h = table[0]['sha256']
        check(digest(h) and h not in hashes,'synthetic samples')
        hashes.add(h)
        for x in table.values():
            check(0<int(x['k'])<int(x['n'])<=6 and x['split']=='held','interior phase')
            check(sum(int(x[k]) for k in ('core','fringe','moving','background','fade'))==int(x['sse']),
                  'synthetic regions')


def audit_native(d,photos,known):
    cases = list(native_sets())
    cards = {(r['api'],r['index']):r['device'] for r in earlier('ports_smoke')}
    folds = {s[1] for s in cases}
    check(len(cases)==9 and len(cards)==4 and len(folds)==5,'native sources')
    shaders = {1000:earlier('compiled')[0]['hlsl_sha256']}
    mapped = set()
    for x in d['native_map']:
        f,m,t = (int(x[k]) for k in ('fold','mode','key'))
        check((f,m) not in mapped and native_key(f,m)==t,'native slot')
        mapped.add((f,m))
        check(x['d3d11_sha']==known[0 if m in CONTROLS else f,m],'native shader origin')
        h = x['hlsl_sha']
        check(digest(h) and shaders.setdefault(t%1000,h)==h,'native source')
    check(mapped=={(f,m) for f in folds for m in NATIVE if m},'native map')
    needed = {(m,s,fmt) for fmt in ('dxil','spv') for m in shaders for s in
              (['refine105'] if m==1000 else [f'select{m}_{tag}' for tag in ('flow','single','paired')])}
    for x in d['compiled']:
        m = int(x['mode'])
        needed.remove((m,x['shader'],x['format']))
        check(int(x['bytes'])>0 and x['hlsl_sha256']==shaders[m] and digest(x['binary_sha256']),'compiled')
    check(not needed,'missing compiled kernels')
    tests = {(a,i,native_key(min(folds),m)) for a,i in cards for m in NATIVE}
    for x in d['ports_smoke']:
        a,i,t = x['api'],x['index'],int(x['mode'])
        tests.remove((a,i,t))
        check(x['device']==cards[a,i] and all(x[k]=='0' for k in ('baseline_changed','still','cut','mid')),'cross API checks')
        check((int(x['changed'])>0)==(t!=0),'native enabled')
    check(not tests,'portable smoke coverage')

    def prior(name):
        return {(r['api'],r['index'],r['clip'],r['start'],r.get('k','')):r for r in earlier(name) if r['mode']=='0'}
    ref = prior('ports_video')
    keys = {(a,i,s,c,str(b),j,n,k,f,m):focus for a,i in cards for s,f,c,b,j,n,focus in cases
            for m in NATIVE for k in range(1,n)}
    comparisons = {}
    for x in d['native_video']:
        a,i,s,c,b = (x[k] for k in ('api','card','set','clip','start'))
        j,n,k,f,m = (int(x[q]) for q in ('j','n','k','fold','mode'))
        focus = keys.pop((a,i,s,c,b,j,n,k,f,m))
        check(cards[a,i]==x['device'] and native_key(f,m)==int(x['key']),'portable key')
        check((k==focus)==bool(x['crop_sse']),'portable crop')
        if k==focus:
            check(0<=int(x['crop_sse'])<=int(x['sse']),'crop total')
        check(0<=int(x['over32'])<=int(x['over8'])<=int(x['over1'])<=1920*1080 and
              0<=int(x['peak'])<=255 and int(x['abs_sum'])>=int(x['peak']),'pixel differences')
        h = x['d3d11_sse']
        check(h==comparisons.setdefault((i,c,b,n,k,m),h),'D3D11 shared results')
        if s in ('six','0') or i=='1':
            name = {'1':'limit_mid','2':'limit_reg'}.get(s,'limit_fast' if i=='1' else 'limit_amd')
            start = b if s in ('six','0') else str(int(b)+j)
            check(photos[name][c,start,str(n),str(k)][m]['sse']==h,'native replay D3D11')
        if s=='six' and m==0:
            other = ref[a,i,c,b,str(k)]
            check(all(x[z]==other[z] for z in ('sse','border','d3d11_sse')),'native baseline')
    check(not keys,'native video coverage')
    mid = prior('ports_mid')
    groups = {(a,i,c,str(b),f,m) for a,i in cards for s,f,c,b,*_ in cases if s=='six' for m in NATIVE}
    for label in ('native_mid','native_time'):
        todo = {(*g,j) for g in groups for j in (range(40) if label=='native_time' else [-1])}
        for x in d[label]:
            a,i,c,b = (x[k] for k in ('api','card','clip','start'))
            f,m,r = int(x['fold']),int(x['mode']),int(x.get('rep','-1'))
            todo.remove((a,i,c,b,f,m,r))
            check(cards[a,i]==x['device'] and int(x['key'])==native_key(f,m),'portable timing key')
            if label=='native_time':
                check(x['side']==('stock' if r%4 in (1,2) else 'lab') and
                      0<float(x['total'])<math.inf,'native ABBA')
            elif m==0:
                check(all(x[z]==mid[a,i,c,b,''][z] for z in ('sse','border')),'native midpoint')
        check(not todo,label)


def audit(d):
    games = audit_training(d)
    audit_balance(d)
    audit_motion(d,'',MOTION)
    audit_motion(d,'limit_',FOLLOW)
    known = {}
    photos = {name:audit_group(d,name,ids,games,known) for name,ids in GROUPS.items()}
    audit_limits(d,photos)
    audit_native(d,photos,known)
    audit_devices(d,games,known,False)
    audit_devices(d,games,known,True)
    cases = {}
    for a,b,*_ in SELECTION:
        for name,n in (('fast',6),('middle',2)):
            values = sorted((int(v[b]['sse'])/int(v[a]['sse'])-1,(k[0],*map(int,k[1:])))
                            for k,v in photos[name].items() if int(k[2])==n and int(v[a]['sse']))
            for i in ([0,-1] if n==6 else [0,len(values)//2,-1]):
                score,key = values[i]
                cases[b,a,*key] = score
    check(len(d['review'])==len(cases),'gallery count')
    for x in d['review']:
        key = (int(x['mode']),int(x['peer']),x['clip'],int(x['start']),int(x['n']),int(x['k']))
        check(int(x['fold'])==games[x['clip']] and math.isclose(100*cases.pop(key),float(x['change']),abs_tol=1e-8),'gallery')
        check(0<=int(x['col'])<=1632 and 0<=int(x['row'])<=918,'crop')
    check(not cases,'missing gallery items')


def members():
    return SOURCE+['results/'+k+'.csv' for k in RAW+DERIVED]


def unpacked():
    raw = ARCHIVE.read_bytes()
    check((HERE/'records.zip.sha256').read_text().split()==[sha(raw),'records.zip'],'archive digest')
    manifest = table((HERE/'index.csv').read_bytes())
    with ZipFile(io.BytesIO(raw)) as z:
        check(members()==z.namelist()==[r['file'] for r in manifest],'file whitelist')
        blobs = {n:z.read(n) for n in members()}
    for r in manifest:
        file = blobs[r['file']]
        check(len(file)==int(r['bytes']) and sha(file)==r['sha256'],r['file'])
    return blobs


def pack(blobs):
    names = members()
    check(set(blobs)==set(names),'archive inventory')
    temp = ARCHIVE.with_suffix('.zip.new')
    with ZipFile(temp,'w') as z:
        for n in names:
            meta = ZipInfo(n,(2026,12,30,0,0,0))
            meta.create_system = 0
            z.writestr(meta,blobs[n],compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(temp) as z:
        check(z.namelist()==names and all(z.read(k)==blobs[k] for k in names),'ZIP readback')
    temp.replace(ARCHIVE)
    listing = report.table('file bytes sha256',([k,len(blobs[k]),sha(blobs[k])] for k in names))
    (HERE/'index.csv').write_bytes(listing)
    (HERE/'records.zip.sha256').write_bytes((sha(ARCHIVE.read_bytes())+'  records.zip\n').encode())
    check(unpacked()==blobs,'second readback')


def require_prior():
    check(sha(PREVIOUS.read_bytes())==PRIOR,'visibility091 archive version')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--work',action='store_true',help='Check a complete local run instead of the archive')
    group.add_argument('--pack',action='store_true',help='Replace this archive after checking a full rerun')
    p.add_argument('--report',type=Path,help='Generate a local interactive scorecard')
    p.add_argument('--unpack',type=Path,help='Extract verified files to a fresh folder')
    args = p.parse_args()
    require_prior()
    if args.work or args.pack:
        home = HERE if (HERE/'study.py').is_file() else WORK/'lab'
        b = {n:(home/n).read_bytes() for n in SOURCE}
        b.update({'results/'+k+'.csv':(WORK/(k+'.csv')).read_bytes() for k in RAW})
    else:
        b = unpacked()
    data = {k:table(b['results/'+k+'.csv']) for k in RAW}
    audit(data)
    calculated = report.derived(data)
    check(set(calculated)==set(DERIVED),'summary tables')
    for name,raw in calculated.items():
        key = 'results/'+name+'.csv'
        if args.work or args.pack:
            b[key] = raw
            (WORK/(name+'.csv')).write_bytes(raw)
        else:
            check(raw==b[key],('summary differs',key))
    if args.pack:
        pack(b)
    if args.unpack:
        dest = args.unpack.resolve()
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
            p.error('Use an empty or new directory')
        for n in members():
            target = dest/n
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:
                f.write(b[n])
    if args.report:
        path = args.report
        if path.suffix.lower()!='.html' or (path.exists() and b'<!-- holdout091 -->' not in path.read_bytes()[:200]):
            p.error('Specify a new HTML file or the previous scorecard')
        page = report.dashboard(calculated,b['dashboard.html'].decode('utf8'),(path.parent/'compare.html').exists(),
                                (path.parent/'cases.html').exists())
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(page)
    print('9 games | 2 gaps | 144 fits + 216 sampling fits | paired D3D11 trials')
    print('suite / mode / SSE % / distortion % / stable edge % / worse than +0.5%')
    for r in table(calculated['scores']):
        if r['game']=='all' and r['suite'] in ('fast','middle') and int(r['mode']) in TIMED:
            print(r['suite'],r['mode'],*['%+.3f'%float(r[k]) for k in
                  ('sse','distortion','stable_sse')],r['worse_half'])
    print('mode / 2x relative error % / 6x smoothness change % / 6x large jumps / line bend %')
    for r in table(calculated['temporal']):
        if r['game']=='all':
            print(r['series'],r['mode'],*(r[k] for k in ('trajectory','smoothness','over3','bend')))
    print('Verified',sum(map(len,data.values())),'measurements and',len(calculated),'tables.')


if __name__=='__main__':
    main()
