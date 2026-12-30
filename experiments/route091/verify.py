"""Check the archive and recompute paired summaries. Standard library only."""
import argparse
import contextlib
import csv
import hashlib
import io
import math
from pathlib import Path
from random import Random
from statistics import median
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]/'build/route091'
SOURCE='PLAN.md TEST.md run.py router.py route.hlsl learn.py early.py early.hlsl collect.py compact.py cross.hlsl response.py stress.py stability.py ports.py protect_edges.py pictures.py sequence.py edges.py rebuild.py assess.py midpoint.py practice.py preview.py review.py viewer.html pair.html'.split()
SCORES='guard/checks train_mask valid_mask protection protect_parity protect_test protect_rapid/photo protect_rapid/tracks protect_mid/photo protect_mid/edges protect_mid/tracks protect_ref protect_stream protect_time confirmed rebuild edge_probe outliers ports_video ports_timing ports_mid ports_smoke compiled stability stability_valid stability_hard hard_pair hard_valid_pair risk hard_valid risk_valid risk_parity hard_test train_labels valid_labels test_labels train_cross valid_cross train_pair valid_pair training early_train gain response oracle valid early_valid compact_valid pair_valid parity early_parity gain_parity pair_parity test pilot_time quick_time blend_time timing matched lines_final segments reference stream synthetic motion checks midpoint/edges library/detail'.split()
SUITES='pilot quick blend stress rapid reg amd library midpoint'.split()
SCORES+=[f'{s}/{x}' for s in SUITES for x in ('photo','tracks')]
SCORES+='frame_rebuild video_train video_hard video_valid video_hard_valid video_fit video_parity video/checks video_time video_test video_amd/photo video_amd/tracks video_rapid/photo video_rapid/tracks video_mid/photo video_mid/tracks video_mid/edges video_ref video_stream'.split()
SCORES+=[f'examples/{tag}{m}' for m in (157,156,154,152) for tag in ('practice_','samples_m','heldout_m')]
SCORES+=['examples/preview_2','examples/preview_6']
PICTURES=(0,80,85,87,105,144,*range(149,160))
BASE=(0,12,31,71)
PILOT=BASE+(40,41,51,52,56,57,64,65,68,69,70,72,73,74)
QUICK=BASE+tuple(range(80,91))
BLEND=BASE+tuple(range(100,114))
STRESS=(0,12,31,71,100,104,106,107,108,*range(120,135))
FINAL=BASE+(80,85,86,87,105,106,107,108,126,127,128,129)
GUARDS=(0,71,80,87,105,140,141,142,143,144,145,146,147)
PORTS=(0,71,85,87,105,108,126,127,129)
ARCHIVE=HERE/'records.zip'


def check(condition,message):
    if not condition:
        raise ValueError(message)


def table(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def paths():
    source=HERE if (HERE/'run.py').is_file() else WORK/'experiments/route091'
    return {**{k:source/k for k in SOURCE},**{f'results/{s}.csv':WORK/(s+'.csv') for s in SCORES}}


def freeze():
    missing=[k for k,p in paths().items() if not p.is_file()]
    check(not missing,('missing source or output',missing))
    # Validate all measurements before touching the frozen reports. Stable member order and metadata.
    package={name:path.read_bytes() for name,path in paths().items()}
    with contextlib.redirect_stdout(io.StringIO()):
        audit(package,False)
    out=io.BytesIO()
    index=io.StringIO(newline='')
    with ZipFile(out,'w') as z:
        w=csv.writer(index,lineterminator='\n')
        w.writerow(('file','bytes','sha256'))
        for name,data in package.items():
            info=ZipInfo(name,(2026,12,30,0,0,0))
            info.create_system=0
            z.writestr(info,data,compress_type=ZIP_DEFLATED,compresslevel=9)
            w.writerow([name,len(data),sha(data)])
    ARCHIVE.write_bytes(out.getvalue())
    (HERE/'index.csv').write_bytes(index.getvalue().encode('utf8'))
    (HERE/'records.zip.sha256').write_text(sha(ARCHIVE.read_bytes())+'  records.zip\n',encoding='ascii',newline='\n')


def files():
    raw=ARCHIVE.read_bytes()
    check((HERE/'records.zip.sha256').read_text().split()==[sha(raw),'records.zip'],'archive digest')
    index=table((HERE/'index.csv').read_bytes())
    expected=list(paths())
    with ZipFile(io.BytesIO(raw)) as z:
        check(z.namelist()==[r['file'] for r in index]==expected,'archive inventory')
        data={}
        for r,k in zip(index,expected):
            b=z.read(k)
            check(str(len(b))==r['bytes'] and sha(b)==r['sha256'],k)
            data[k]=b
    return data


def group(rows,keys):
    out={}
    for r in rows:
        key=tuple(r[k] for k in keys.split())
        out.setdefault(key,[]).append(r)
    return out


def paired(rows,keys,n,modes,same=''):
    g=group(rows,keys)
    check(len(g)==n,(keys,len(g),n))
    for key,items in g.items():
        check(sorted(int(r['mode']) for r in items)==sorted(modes),key)
        for col in same.split():
            check(len({r[col] for r in items})==1,(key,col))
    return g


def total(rows,m,key):
    return sum(float(r[key]) for r in rows if r['mode']==str(m))


def delta(rows,m,key,base=0):
    den=total(rows,base,key)
    return 100*(total(rows,m,key)/den-1) if den else float('nan')


def percentile(values,p):
    a=sorted(values)
    x=p*(len(a)-1)
    i=int(x)
    return a[i]+(x-i)*(a[min(i+1,len(a)-1)]-a[i])


def summary(rows,modes,fields,base=0):
    print('mode',fields,'vs',base,'%')
    for m in modes:
        if m!=base:
            print(m,*(f'{delta(rows,m,k,base):+.4f}' for k in fields.split()))


def validate_training(rows,detail):
    all_sources=set()
    for split,start,count in [('train',641000,640),('valid',645000,96),('test',649000,96),
                              ('hard',657000,384),('hard_valid',658000,96)]:
        hard=split.startswith('hard')
        r=rows[split+('_pair' if hard else '_labels')]
        seeds=list(range(start,start+count))
        check([int(a['seed']) for a in r]==seeds,split)
        check(all(len(a['rows_sha256'])==64 and len(a['source_sha256'])==64 for a in r),split)
        sources={a['source_sha256'] for a in r}
        check(len(sources)==count and not sources&all_sources,split+' overlap')
        all_sources|=sources
        if not hard and split!='test':
            cross=rows[split+'_cross']
            sizes=['cross','narrow','broad'] if split=='valid' else ['cross']
            check([(int(a['seed']),a['radius']) for a in cross]==[(k,s) for k in seeds for s in sizes],split)
            check([int(a['seed']) for a in rows[split+'_pair']]==seeds,split)
            check(all(len(a['rows_sha256'])==64 and 0<int(a['count'])<=4096 for a in cross+rows[split+'_pair']),split+' sample digests')
    checks=rows['confirmed']
    check(len(checks)==192,'confirmation sizes')
    known={a['seed']:a['source_sha256'] for a in rows['test_labels']}
    answers={(a['seed'],a['mode']):a['sse'] for name in ('test','hard_test') for a in rows[name]}
    for a in checks:
        if a['seed'] in known:
            check(known[a['seed']]==a['source_sha256'],'confirmation source')
        else:
            all_sources.add(a['source_sha256'])
        check(all(answers[a['seed'],str(m)]==a['sse'+str(m)] for m in (0,87,108,129)),'confirmation scores')
    check(len(all_sources)==1408 and len(group(checks,'seed'))==192,'seed and source independence')
    print(len(all_sources),'unique procedural scenes, 192 confirmed')
    for score,parity,modes in [('training','parity',range(50,59)),('early_train','early_parity',range(60,68)),
                               ('gain','gain_parity',range(85,91)),('response','pair_parity',range(106,114)),
                               ('risk','risk_parity',range(120,130))]:
        data=rows[score]
        p=rows[parity]
        paired(p,'device',2,modes)
        check(all(int(r['count'])==8192 and 0<=float(r['max_abs'])<1e-4 for r in p),parity)
        for m in modes:
            a=[r for r in data if int(r['mode'])==m]
            check(len({r['hlsl_sha256'] for r in a})==1 and len(a[0]['hlsl_sha256'])==64,m)
            check(all(int(r['train'])>0 and int(r['parameters'])>0 and int(r['steps'])>0 for r in a),m)
            if score=='risk':
                check({r['distribution'] for r in a}=={'ordinary','hard'} and len(a)==2,m)
            else:
                check(sorted(int(r['layer']) for r in a)==[-1,0,1,2],m)
                for k in ('count','less1','over3','epe'):
                    check(math.isclose(float(a[0][k]),sum(float(v[k]) for v in a[1:])),(score,m,k))
        print(score,'GPU predictor max abs',max(float(a['max_abs']) for a in p))
    for name,first,ms in [('valid',645000,BASE+(40,41,*range(50,59))),
                           ('early_valid',645000,BASE+(*range(60,71),72,73,74)),('compact_valid',645000,QUICK),
                           ('pair_valid',645000,BLEND),('risk_valid',645000,STRESS),
                           ('hard_valid',658000,STRESS),('test',649000,FINAL),('hard_test',659000,FINAL)]:
        r=rows[name]
        paired(r,'seed',96,ms,'n')
        check({int(t['seed']) for t in r}==set(range(first,first+96)),name)
        if detail or name in ('test','hard_test'):
            print(name,sum(int(t['n'])-1 for t in r if t['mode']=='0'),'images per mode')
            summary(r,ms,'sse mae edge hud rim')
    check([int(a['mode']) for a in rows['rebuild']]==[87,129,108],'rebuild check')
    for row in rows['rebuild']:
        m=int(row['mode'])
        table_name={87:'gain',108:'response',129:'risk'}[m]
        ref=next(r for r in rows[table_name] if int(r['mode'])==m)
        check(row['hlsl_sha256']==ref['hlsl_sha256'] and row['count']==ref['train'] and
              row['parameters']==ref['parameters'] and row['steps']==ref['steps'] and
              len(row['rgb_sha256'])==64 and int(row['max_abs'])==0,'standalone rebuild')
        print('rebuild',m,row['count'],'samples collection/fit/total s',
              *(round(float(row[k]),2) for k in ('collect_s','fit_s','total_s')))
    schedule=rows['stability']
    check([int(r['mode']) for r in schedule]==list(range(200,210)),'trial inventory')
    for j,parent,score in [(202,87,'gain'),(207,108,'response')]:
        trial=schedule[j-200]
        ref=next(r for r in rows[score] if int(r['mode'])==parent)
        check(trial['hlsl_sha256']==ref['hlsl_sha256'] and trial['rows']==ref['train'],('refit',parent))
        for label in ('stability_valid','stability_hard'):
            ms=(0,85,86,87,106,107,108,*range(200,210))
            groups=paired(rows[label],'seed',96,ms,'n')
            for block in groups.values():
                a,b=[r for r in block if int(r['mode']) in (parent,j)]
                check(all(a[k]==b[k] for k in a if k!='mode'),('refit renders',parent))
    if detail:
        for tag in ('stability_valid','stability_hard'):
            print(tag)
            summary(rows[tag],ms,'sse mae edge hud rim')
    for n in ('valid','early_valid','compact_valid','pair_valid'):
        for m in BASE:
            one=[r for r in rows[n] if int(r['mode'])==m]
            two=[r for r in rows['risk_valid'] if int(r['mode'])==m]
            check(one==two,('synthetic anchors',n,m))
    for split,name in [('valid','pair_valid'),('hard_valid','hard_valid')]:
        match={r['seed']:r for r in rows[split+'_pair']}
        for r in rows[name]:
            if r['mode'] in ('100','101'):
                check(r['sse']==match[r['seed']]['all'+r['mode'][-1]],('teacher outputs',name,r))


def timings(rows,rates,modes,detail):
    parts=group(rows,'device n')
    check(len(parts)==2*len(rates) and {int(k[1]) for k in parts}==set(rates),'timing coverage')
    for key,data in parts.items():
        windows=group(data,'clip start')
        check(len(windows)==6 and all({int(r['rep']) for r in p}==set(range(2*len(modes))) for p in windows.values()),key)
        pairs=paired(data,'clip start rep',12*len(modes),modes)
        check(all(float(r['flow'])>0 and float(r['fusion'])>0 and
                  math.isclose(float(r['flow'])+float(r['fusion']),float(r['total'])) for r in data),key)
        if not detail:continue
        print(*key,'mode P50 P95 delta_ms paired_pct')
        values={m:[total(r,m,'total') for r in pairs.values()] for m in modes}
        for m,x in values.items():
            d=[y-z for y,z in zip(x,values[0])]
            rate=[100*(y/z-1) for y,z in zip(x,values[0])]
            print(m,*(f'{t:.4f}' for t in (median(x),percentile(x,.95),median(d),median(rate))))


def intervals(rows,key,modes,base=0):
    # Resample whole recordings with replacement, keeping every pair and phase together.
    clips=list(group(rows,'clip').values())
    rng=Random(20261230)
    n=len(clips)
    boot=[rng.choices(range(n),k=n) for _ in range(5000)]
    ref=[total(c,base,key) for c in clips]
    den=[sum(ref[i] for i in pick) for pick in boot]
    print('paired clip bootstrap',key,'vs',base,len(clips),'clips')
    for m in modes:
        if m==base:continue
        x=[total(c,m,key) for c in clips]
        effects=[100*(sum(x[i] for i in sample)/d-1) for sample,d in zip(boot,den) if d]
        print(m,*(f'{t:+.4f}' for t in (delta(rows,m,key,base),percentile(effects,.025),percentile(effects,.975))))


def photo_map(rows,modes):
    return {(r['clip'],r['start'],r['n'],r['k'],r['mode']):(r['sse'],r['border']) for r in rows if int(r['mode']) in modes}


def batch_choice(tag,q,r):
    """Post-hoc diagnostic only. Never expose the intermediate frames to an actual selector."""
    frames=group(q,'clip start n')
    tracks=group(r,'clip start n')
    choices=(85,105)
    best={k:min(choices,key=lambda m:total(g,m,'sse')) for k,g in frames.items()}
    for k,g in frames.items():
        check(all({int(y['k']) for y in g if y['mode']==str(m)}==set(range(1,int(k[2])))
                  for m in choices),(tag,k,'complete batch'))
    print(tag,'whole-pair selection: picks 85, batches, SSE %, missing %, distortion %')
    for label,selection in [('known reference',best),
                            ('2-frame gap', {k:85 if k[2]=='2' else 105 for k in frames})]:
        def effect(rows,groups,col):
            score=sum(total(g,selection[k],col) for k,g in groups.items())
            if label=='known reference' and col=='sse':
                check(score<=min(total(rows,m,col) for m in choices),'reference selection')
            return f'{100*(score/total(rows,0,col)-1):+.4f}'
        print(label,sum(m==85 for m in selection.values()),len(frames),
              effect(q,frames,'sse'),effect(q,frames,'missing'),effect(r,tracks,'distortion'))


def validate_video(rows,detail):
    previous=HERE.parent/'geometry091/records.zip'
    check(sha(previous.read_bytes())=='5373fbd33c2401c9063158974f6e66d737127ba56133cd6bfd04ba5fca8843cc','geometry archive')
    with ZipFile(previous) as z:
        old={tag:table(z.read('results/'+tag+'/photo.csv')) for tag in ('rapid','reg','amd')}
        segments=table(z.read('results/segments.csv'))
    development=dict(pilot=PILOT,quick=QUICK,blend=BLEND,stress=STRESS)
    for tag in SUITES:
        modes=development.get(tag,FINAL)
        expected={'reg':378,'library':124,'midpoint':252}.get(tag,270)
        q,r=rows[tag+'/photo'],rows[tag+'/tracks']
        groups=paired(q,'clip start n k',expected,modes,'true_edges')
        check(len(group(q,'clip'))=={'reg':21,'midpoint':21}.get(tag,12),(tag,'recordings'))
        reference=old.get('rapid' if tag in development else tag)
        if reference:
            check(photo_map(q,BASE)==photo_map(reference,BASE),(tag,'archived baseline and anchors'))
        if tag in development:
            overlap=set(modes)&set(FINAL)
            check(photo_map(q,overlap)==photo_map(rows['rapid/photo'],overlap),(tag,'rapid replay'))
        want={key[:3] for key in groups}
        got=paired(r,'clip start n',len(group(r,'clip start n')),modes,'count common steps neighbours')
        check(set(got)<=want,(tag,'track pairing'))
        check(all(0<=int(a['common'])<=int(a['valid'])<=int(a['count']) and
                  int(a['steps'])==int(a['common'])*(int(a['n'])-1) for a in r),tag)
        print(tag,'frames',len(groups),'tracks',len(got),'of',len(want))
        if tag not in development:
            batch_choice(tag,q,r)
        if detail or tag not in development:
            summary(q,modes,'sse border missing extra')
            summary(r,modes,'distortion acceleration')
        if detail:
            print(tag,'frame SSE better/worse >0.5%, min %, max %')
            for m in modes[1:]:
                changes=[delta(x,m,'sse') for x in groups.values() if total(x,0,'sse')]
                print(m,sum(d<-.5 for d in changes),sum(d>.5 for d in changes),
                      f'{min(changes):+.3f} {max(changes):+.3f}')
            if tag in development:continue
            for (n,),g in group(q,'n').items():
                print(tag,n)
                summary(g,modes,'sse border missing')
                summary([a for a in r if a['n']==n],modes,'distortion acceleration')
            if tag in ('rapid','reg','library','midpoint'):
                intervals(q,'sse',modes)
                intervals(r,'distortion',modes)
    if detail:
        for tag in ('rapid','midpoint','reg','library'):
            print('direct controls',tag)
            for model,other in [(87,85),(87,86),(108,107),(129,126),(129,127)]:
                intervals(rows[tag+'/photo'],'sse',[model],other)
                intervals(rows[tag+'/tracks'],'distortion',[model],other)
                intervals(rows[tag+'/photo'],'missing',[model],other)
    # The short midpoints are also a subset of the 252 images at fixed input rate.
    sub=photo_map([r for r in rows['reg/photo'] if r['n']=='2'],FINAL)
    lookup=photo_map(rows['midpoint/photo'],FINAL)
    check(all(lookup[k]==v for k,v in sub.items()),'midpoint replay')
    paired(rows['midpoint/edges'],'clip start',252,FINAL,'stable moving')
    print('midpoint')
    summary(rows['midpoint/edges'],FINAL,'stable_sse moving_sse abs_error laplace')
    probe=rows['edge_probe']
    edge_modes=(0,31,71,85,87,105,108,129)
    paired(probe,'clip start',252,edge_modes,'truth reference_peak')
    orig={(a['clip'],a['start'],a['mode']):a for a in rows['midpoint/photo']}
    for a in probe:
        ref=orig[a['clip'],a['start'],a['mode']]
        key=orig[a['clip'],a['start'],'0']
        check(a['truth']==ref['true_edges'] and a['missed']==ref['missing'],'edges source')
        check(int(a['missed'])==sum(int(a[k]) for k in ['faint','displaced','either','neither']),'edge subsets')
        check(int(a['lost'])==sum(int(a[k]) for k in ['faint_lost','shifted_lost','either_lost','neither_lost']),'edge lost subsets')
        check(int(a['lost'])-int(a['gained'])==int(ref['missing'])-int(key['missing']),'edge balance')
    print('mode miss rate % / lost gained / threshold_only tolerance_only both neither / peak delta %')
    for m in edge_modes:
        print(m,round(100*total(probe,m,'missed')/total(probe,m,'truth'),5),
              *(int(total(probe,m,k)) for k in ('lost','gained','faint_lost','shifted_lost','either_lost','neither_lost')),
              round(delta(probe,m,'output_peak'),4))
    extra=rows['library/detail']
    paired(extra,'clip start n k',124,FINAL,'width height reference')
    summary(extra,FINAL,'edge_error contrast')
    check(not set(group(extra,'clip')) & (set(group(rows['rapid/photo'],'clip'))|set(group(rows['reg/photo'],'clip'))),'recording overlap')
    # Image-space oracle, inaccessible at runtime.
    lookup=photo_map(rows['rapid/photo'],BASE)
    data=rows['oracle']
    check(len(data)==1350,'oracle')
    for (tile,n),g in sorted(group(data,'tile n').items()):
        check(len(g)==30*(int(n)-1) and len(group(g,'clip start k'))==len(g),'phase coverage')
        for a in g:
            for m in BASE:
                check(a['sse'+str(m)]==lookup[a['clip'],a['start'],n,a['k'],str(m)][0],(tile,n,m))
            check(int(a['best'])<=int(a['best_shared']),'oracle order')
        sums={k:sum(int(a[k]) for a in g) for k in ('best','best_shared','sse0','sse12','sse31','sse71')}
        check(sums['best_shared']<=min(v for k,v in sums.items() if k.startswith('sse')),'shared selection')
        if tile=='8' or detail:
            print('tile',tile,n,*(f"{100*(sums[k]/sums['sse0']-1):+.4f}" for k in ('best','best_shared')))
    return segments


def validate_motion(rows,prior,detail):
    for name,n in [('reference','2'),('stream','4'),('stream','6')]:
        r=[a for a in rows[name] if a['n']==n]
        paired(r,'clip start frame',210,FINAL,'moving common pairs')
        windows=group(r,'clip start')
        check(len(windows)==42,'stream windows')
        print(name,n,'relative %, single %, windows improved, >3 px')
        for m in FINAL:
            wins=sum(total(g,m,'relative')<total(g,0,'relative') for g in windows.values())
            print(m,f"{delta(r,m,'relative'):+.4f} {delta(r,m,'total'):+.4f}",wins,int(total(r,m,'over3')))
        if detail:
            intervals(r,'relative',FINAL)
            for model,other in [(87,85),(108,107),(129,126),(129,127)]:
                intervals(r,'relative',[model],other)
    lines=rows['lines_final']
    paired(lines,'clip start span n',216,FINAL,'selected shared')
    seg=rows['segments']
    check(len(seg)==total(lines,0,'shared') and total(lines,0,'selected')==9810,'lines')
    print(len(seg),'lines, mean bend, >0.5, >1, penalty %')
    for m in FINAL:
        values=[float(r['m'+str(m)]) for r in seg]
        count=sum(b>.5 for b in values)
        check(count==total(lines,m,'overhalf') and abs(sum(values)-total(lines,m,'bend'))<.001,m)
        print(m,f'{sum(values)/len(seg):.6f}',count,sum(b>1 for b in values),f"{delta(lines,m,'penalty'):+.4f}")
    coords='clip start span n x1 y1 x2 y2'
    shared=group(prior,coords)
    common=[(v[0],shared[k][0]) for k,v in group(seg,coords).items() if k in shared]
    check(all(a['m'+str(m)]==b['m'+str(m)] for a,b in common for m in BASE),'shared lines')
    print('common lines with previous run',len(common))
    syn,motion=rows['synthetic'],rows['motion']
    paired(syn,'kind seed axis amount k',180,FINAL)
    paired(motion,'kind seed axis amount',36,FINAL,'shared pairs')
    for r in syn:
        check(int(r['sse'])==sum(int(r[k]) for k in ('both','one','none'))==int(r['border'])+int(r['inside']),'region sums')
    print('analytic foreground and HUD')
    summary([r for r in syn if r['kind']=='layer'],FINAL,'sse exposed rim core hud')
    summary([r for r in motion if r['kind']=='layer'],FINAL,'deformation jitter')



def validate_ports(rows):
    kernels=rows['compiled']
    planned=(12,31,71,80,85,86,87,88,100,105,106,107,108,109,*range(120,135))
    paired(kernels,'format',2,planned)
    for block in group(kernels,'mode').values():
        check({r['format'] for r in block}=={'dxil','spv'} and len({r['hlsl_sha256'] for r in block})==1,'kernel formats')
        check(all(int(r['bytes'])>0 and len(r['binary_sha256'])==64 for r in block),'binary digest')
    smoke=rows['ports_smoke']
    paired(smoke,'api index device',4,(0,71,87,108,128,134))
    for r in smoke:
        check(all(int(r[k])==0 for k in ('baseline_changed','still','cut','mid')) and
              (int(r['mode'])==0)==(int(r['changed'])==0),r)
    wide=group(rows['ports_video'],'api index device')
    check(set(wide)==set(group(smoke,'api index device'))==set(group(rows['ports_timing'],'api index device')),'ports')
    frames={d:photo_map(rows[name+'/photo'],PORTS) for d,name in [('0','amd'),('1','rapid')]}
    targets=rows['outliers']
    paired(targets,'api index device',4,PORTS)
    for a in targets:
        same=[r for r in wide[a['api'],a['index'],a['device']] if r['mode']==a['mode']]
        ref=max(same,key=lambda x:(int(x['cross_max']),int(x['cross_abs'])))
        check(a['channels_abs']==ref['cross_abs'] and a['max']==ref['cross_max'] and
              all(a[k]==ref[k] for k in ('clip','start','k')),'cross API outlier')
        check(0<=int(a['over32'])<=int(a['over8'])<=int(a['over1'])<=int(a['changed'])<=1920*1080,'outlier counts')
    print('max over 1/8/32 in selected worst frames',*(max(int(a[k]) for a in targets) for k in ('over1','over8','over32')))
    for key,q in wide.items():
        api,device,name=key
        paired(q,'clip start k',30,PORTS)
        print(api,name,'mode, wide SSE %, cross MAE (levels), max')
        for a in q:
            ref=frames[device][a['clip'],a['start'],'6',a['k'],a['mode']]
            check(a['d3d11_sse']==ref[0] and int(a['values'])==1920*1080*3,(key,a))
        for m in PORTS:
            print(m,f"{delta(q,m,'sse'):+.4f}",f"{total(q,m,'cross_abs')/total(q,m,'values'):.8f}",
                  max(int(a['cross_max']) for a in q if int(a['mode'])==m))
        g=group(rows['ports_timing'],'api index device')[key]
        photo=group(rows['ports_mid'],'api index device')[key]
        paired(photo,'clip start',6,PORTS)
        check(set(group(q,'clip start'))==set(group(photo,'clip start')),'native windows')
        paired(g,'clip start rep',240,PORTS)
        print(api,name,'mode, P50/P95, paired delta ms, fixed midpoint SSE %')
        for m in PORTS:
            values=[]
            diff=[]
            per=group([a for a in g if int(a['mode'])==m],'clip start')
            check(len(per)==6,key)
            for sample in per.values():
                check([int(a['rep']) for a in sample]==list(range(40)),'timestamp order')
                check([a['side'] for a in sample]==['lab','stock','stock','lab']*10,'ABBA')
                ms=[float(a['total']) for a in sample]
                check(min(ms)>0,'timestamp')
                for j in range(0,40,4):
                    values.extend([ms[j],ms[j+3]])
                    diff.extend([ms[j]-ms[j+1],ms[j+3]-ms[j+2]])
            print(m,f"{median(values):.4f} {percentile(values,.95):.4f} {median(diff):+.4f} {delta(photo,m,'sse'):+.4f}")


def validate_protection(rows,detail):
    print('Protecting overlays and contours')
    for name in ('train','valid'):
        original=rows[name+'_labels']
        masks=rows[name+'_mask']
        check([(a['seed'],a['source_sha256']) for a in original]==
              [(a['seed'],a['source_sha256']) for a in masks],name+' training masks')
        check(all(len(a['mask_sha256'])==64 and all(0<=int(a[k])<=4096 for k in ('hud','contour','boundary'))
                  for a in masks),'label integrity')
    data=rows['protection']
    paired(data,'region',3,range(142,148),'count')
    paired(rows['protect_parity'],'device',2,range(142,148))
    check(all(int(a['count'])==8192 and 0<=float(a['max_abs'])<.0001 for a in rows['protect_parity']),'guard parity')
    print('GPU guard max abs',max(float(a['max_abs']) for a in rows['protect_parity']))
    for (m,),part in group(data,'mode').items():
        check(len({a['hlsl_sha256'] for a in part})==1 and sum(int(a['count']) for a in part)==96*4096,m)
        check(all(0<=float(a['gain'])<=1 and int(a['train'])==2325145 and int(a['steps'])==5000 for a in part),m)
        print(m,*(a['region']+' '+str(round(float(a['gain']),4)) for a in part))
    validate_followup(rows,detail,'protect',GUARDS,661000)


def validate_followup(rows,detail,prefix,options,offset):
    hashes={a['source_sha256'] for k in ('train_labels','test_labels','valid_labels','hard_pair','hard_valid_pair','confirmed')
            for a in rows[k]}
    if prefix=='video':
        hashes.update(a['source_sha256'] for a in rows['protect_test'])
    sets=group(rows[prefix+'_test'],'split')
    check(len(sets)==2,'guard test split')
    for tag,start in [('ordinary',offset),('stress',offset+1000)]:
        data=sets[tag,]
        paired(data,'seed',96,options,'source_sha256 n edges')
        check({int(r['seed']) for r in data}==set(range(start,start+96)),tag)
        keys={r['source_sha256'] for r in data}
        check(len(keys)==96 and not keys&hashes,'guard test overlap')
        hashes.update(keys)
        print(tag,sum(int(r['n'])-1 for r in data if r['mode']=='0'),'images')
        summary(data,options,'sse hud rim edge missed extra peak')
    for label,base,n in [(prefix+'_mid','midpoint',252),(prefix+'_rapid','rapid',270)]:
        print(label)
        q=rows[label+'/photo']
        paired(q,'clip start n k',n,options,'true_edges')
        r=rows[label+'/tracks']
        paired(r,'clip start n',252 if n==252 else 90,options,'count common steps neighbours')
        check(photo_map(q,options[:5])==photo_map(rows[base+'/photo'],options[:5]),label+' vs main images')
        if prefix=='video':
            same=[0,80,87,105,144]
            check(photo_map(q,same)==photo_map(rows['protect_'+('mid' if n==252 else 'rapid')+'/photo'],same),label+' vs prior')
        summary(q,options,'sse missing extra')
        comparison=list(group(q,'clip start n k').values())
        print('mode better/worse than 0.5% by frame')
        for m in options[1:]:
            change=[delta(t,m,'sse') for t in comparison if total(t,0,'sse')]
            print(m,sum(x<-.5 for x in change),sum(x>.5 for x in change))
        summary(r,options,'distortion acceleration')
        if detail:
            intervals(q,'missing',options)
            intervals(r,'distortion',options)
    paired(rows[prefix+'_mid/edges'],'clip start',252,options,'stable moving')
    summary(rows[prefix+'_mid/edges'],options,'stable_sse moving_sse laplace')
    for name in [prefix+'_ref',prefix+'_stream']:
        print(name)
        r=rows[name]
        paired(r,'clip start frame n',210,options,'moving common pairs')
        check(len(group(r,'clip start'))==42 and {int(a['n']) for a in r}=={2 if name.endswith('_ref') else 6},'window coverage')
        summary(r,options,'relative total over3')
        if detail:intervals(r,'relative',options)
    if detail:
        base,rivals=(143,(144,145)) if prefix=='protect' else (156,(157,158,159))
        for name,key in [('rapid/photo','sse'),('rapid/tracks','distortion'),('mid/photo','sse'),
                         ('mid/photo','missing'),('ref','relative'),('stream','relative')]:
            print(prefix,name)
            intervals(rows[prefix+'_'+name],key,rivals,base)
    timings(rows[prefix+'_time'],(6,),options,True)


def validate_examples(rows):
    for n,first,second,index in ((2,157,156,0),(6,154,152,1)):
        preview=rows[f'examples/preview_{n}']
        paired(preview,'k',n-1,(0,80,105,first,second),'n')
        expected={(r['k'],r['mode']):int(r['sse']) for r in preview}
        for m in (first,second):
            samples=rows[f'examples/samples_m{m}']
            cfg,=rows[f'examples/practice_{m}']
            check(samples==rows[f'examples/samples_m{first}'] and len(samples)==24 and
                  len({a['key'] for a in samples})==24,'example cache reuse')
            check([int(r['pair']) for r in samples]==list(range(24)) and all(int(r['n'])==n and
                  len(r['rows_sha256'])==64 for r in samples),'input sample digests')
            check(int(cfg['cached'])==int(m==second) and int(cfg['mode'])==m and cfg['origin']=='images' and
                  int(cfg['count'])==sum(int(a['count']) for a in samples) and len(cfg['hlsl_sha256'])==64,m)
            held=rows[f'examples/heldout_m{m}']
            paired(held,'pair k',8*(n-1),(0,80,105,m),'reference_sha256 n')
            check(len(group(held,'pair'))==8 and {int(a['n']) for a in held}=={n},'demo coverage')
            for r in held:
                if int(r['pair'])==index:
                    check(int(r['sse'])==expected[r['k'],r['mode']],'preview vs held-out SSE')
            print('ordered PNG input',m,n,'x',cfg['count'],'rows',f"{delta(held,m,'sse'):+.4f}%")


def validate_pictures(rows,detail):
    validate_examples(rows)
    seen=set()
    counts={}
    for name,first,num in [('train',641000,320),('hard',657000,320),('valid',645000,96),('hard_valid',658000,96)]:
        data=rows['video_'+name]
        check([int(r['seed']) for r in data]==list(range(first,first+num)),name)
        check(all(len(r['frame_sha256'])==len(r['rows_sha256'])==64 and
                  0<=float(r['gap'])<.001 and 0<=int(r['usable'])<=4096 for r in data),name)
        fingerprints={r['frame_sha256'] for r in data}
        check(len(fingerprints)==num and not seen&fingerprints,'duplicate image sequence')
        seen.update(fingerprints)
        counts[name]=sum(int(r['usable']) for r in data)
        if name.endswith('valid'):
            ref=rows['compact_valid' if name=='valid' else 'hard_valid']
            orig={(r['seed'],r['mode']):r['sse'] for r in ref}
            for r in data:
                check(r['sse0']==orig[r['seed'],'0'],'mismatched original')
                if name=='valid':
                    check(r['sse80']==orig[r['seed'],'80'],'mismatched cross control')
    models=range(150,160)
    train=rows['video_fit']
    paired(train,'split',2,models,'train count')
    for item in train:
        check(int(item['count'])==counts[item['split']] and int(item['train'])==counts['train']+counts['hard'],'image training rows')
        check(0<=float(item['strength'])<=1 and int(item['below10'])+int(item['above90'])<=int(item['count']),'gain')
    for m,part in group(train,'mode').items():
        check(len({x['hlsl_sha256'] for x in part})==1 and len(part[0]['hlsl_sha256'])==64,m)
    check([r['mode'] for r in rows['frame_rebuild']]==['157','154'],'independent ordered-frame rebuild')
    for i,r in enumerate(rows['frame_rebuild']):
        ref=next(a for a in train if a['mode']==r['mode'])
        check(r['hlsl_sha256']==ref['hlsl_sha256'] and r['count']==ref['train'] and
              r['parameters']==ref['parameters'] and r['steps']==ref['steps'] and int(r['cached'])==i and
              len(r['rgb_sha256'])==len(r['json_sha256'])==64 and int(r['max_abs'])==0,'frame-only weights')
        print('frame rebuild',r['mode'],r['count'],'samples in',round(float(r['total_s']),2),'s')
    parity=rows['video_parity']
    paired(parity,'device',2,models)
    check(all(int(a['count'])==8192 and 0<=float(a['max_abs'])<.0001 for a in parity),'pictures parity')
    print('Image pairs',counts,'max GPU difference',max(float(a['max_abs']) for a in parity))
    validate_followup(rows,detail,'video',PICTURES,671000)
    check(photo_map(rows['video_amd/photo'],PICTURES[:5])==photo_map(rows['amd/photo'],PICTURES[:5]),'Radeon vs main')
    paired(rows['video_amd/photo'],'clip start n k',270,PICTURES,'true_edges')
    paired(rows['video_amd/tracks'],'clip start n',90,PICTURES,'count common steps neighbours')
    print('Radeon image-only regression')
    summary(rows['video_amd/photo'],PICTURES,'sse missing extra')
    summary(rows['video_amd/tracks'],PICTURES,'distortion acceleration')


def audit(data,detail):
    rows={name:table(data['results/'+name+'.csv']) for name in SCORES}
    validate_training(rows,detail)
    prior=validate_video(rows,detail)
    validate_motion(rows,prior,detail)
    validate_ports(rows)
    validate_protection(rows,detail)
    validate_pictures(rows,detail)
    for name,options in [('checks',FINAL),('guard/checks',GUARDS),('video/checks',PICTURES)]:
        paired(rows[name],'device n',10,options+(99,))
        check({r['n'] for r in rows[name]}==set('23456'),name)
        for row in rows[name]:
            check(all(int(row[k])==0 for k in ('mid','still','cut','reset')),row)
            check(int(row['mode']) not in (0,99) or int(row['identity'])==0,row)
        print(name,len(rows[name]),'max reverse',max(int(a['reverse']) for a in rows[name]))
    for name,ms in [('pilot_time',PILOT),('quick_time',QUICK),('blend_time',BLEND),('timing',FINAL),('matched',FINAL)]:
        print(name)
        timings(rows[name],(2,4,6) if name=='timing' else (6,),ms,detail or ms==FINAL)



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detail',action='store_true',help='Print all comparisons, timings and clip-based intervals')
    parser.add_argument('--pack',action='store_true',help='Rebuild the zip and manifests from local source and measurements')
    args=parser.parse_args()
    if args.pack:
        freeze()
    data=files()
    if args.detail:
        audit(data,True)
    else:
        with contextlib.redirect_stdout(io.StringIO()):
            audit(data,False)
        print('D3D11: rapid distortion, 2x midpoint SSE, 2x and 6x relative jumps')
        scores=[(table(data['results/'+name+'.csv']),key) for name,key in [
            ('rapid/tracks','distortion'),('midpoint/photo','sse'),('reference','relative'),('stream','relative')]]
        scores[-1]=([r for r in scores[-1][0] if r['n']=='6'],'relative')
        for m in (71,85,87,105,108,129):
            print(m,*(f'{delta(r,m,k):+.3f}%' for r,k in scores))
        print('2x uses real reference motion. 6x measures smoothness only. Use --detail for all checks.')
    print(f'OK: {len(SOURCE)} sources, {len(SCORES)} CSVs, verified archive and paired measurements')


if __name__=='__main__':
    main()
