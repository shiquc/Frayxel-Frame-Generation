"""Verify measurements and recompute comparisons without installing dependencies or a GPU."""
import argparse
import csv
import hashlib
import io
import math
import sys
from pathlib import Path
from statistics import median
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import metrics

WORK=HERE.parents[1]/'build/visibility091'
ARCHIVE=HERE/'records.zip'
SOURCE=('PLAN.md TEST.md run.py router.py samples.py features.hlsl learn.py extra.py bounds.py detail.py '
        'phase.py replica.py joint.py focus.py local_models.py refined.py stability.py evaluate.py '
        'follow.py shortlist.py confirm.py pilot.py native_eval.py overlay.py checks.py practice.py review.py interior.py interior.hlsl extra_confirm.py ink.py ink.hlsl ink_confirm.py ink_report.py ink.html glyph.py glyph.hlsl glyph_confirm.py '
        'curve.py budget.py shader_cost.py transfer.py more_review.py dashboard.html').split()
TRAIN=('training','training2','training3','training_exact','training4','training5','training6','training7','training8','training9','training9b')
SCORES=('ordinary stress valid challenge detail_ordinary detail_stress exact_ordinary exact_stress '
        'focus_ordinary focus_stress refined_ordinary refined_stress bounds validation validation2 '
        'windows sources kernels recheck checks integrity repeat_18421 repeat_36791 repeat_92143 repeat '
        'confirm hard_confirm novel lines_final segments reference stream overlay midpoint/edges library/detail '
        'ports_smoke ports_video ports_timing ports_mid compiled outliers matched timing pilot pilot5 pilot6 review').split()
DEV=('','2','3','_exact','4','5','6')
SUITES=['quick'+x for x in DEV]+['rapid','reg','amd','library','midpoint']
SCORES.extend(TRAIN)
SCORES.extend('parity7 rays_ordinary rays_stress screen7 quick7/photo quick7/tracks pilot7 extra_fine extra_hard extra_video/photo extra_video/tracks extra_time integrity7 extra_mid/photo extra_mid/tracks extra_mid/edges extra_ref extra_stream'.split())
SCORES.extend('ink parity8 screen8 quick8/photo quick8/tracks pilot8 ink_test ink_video/photo ink_video/tracks ink_time ink_checks ink_mid/photo ink_mid/tracks ink_mid/edges ink_overlay ink_case'.split())
SCORES.extend('glyph parity9 screen9 quick9/photo quick9/tracks pilot9 glyph_test glyph_video/photo glyph_video/tracks glyph_time glyph_checks glyph_mid/photo glyph_mid/tracks glyph_mid/edges glyph_overlay glyph_case'.split())
SCORES.extend('risk parity9b screen9b quick9b/photo quick9b/tracks glyph_reg/photo glyph_reg/tracks glyph_amd/photo glyph_amd/tracks glyph_ref glyph_stream'.split())
SCORES.extend(tag+x for x in DEV for tag in ('parity','screen'))
SCORES.extend(name+'/'+kind for name in SUITES for kind in ('photo','tracks'))
SCORES.extend(f'practice/set-demo{n}/{x}' for n in (2,6) for x in ('image_samples','fit_focus','fit_refined','held',f'preview-{n}x/metrics'))
SCORES.extend('practice/set-filetrain/'+x for x in ('image_samples','fit_focus','fit_refined','held'))
SCORES.extend('practice/set-procedural/'+x for x in ('fit_focus','fit_refined','preview/metrics'))
SCORES.extend('practice/set-combined/'+x for x in ('fit_focus','fit_rays','fit_ink','fit_glyph','preview/metrics'))
SCORES.extend(f'practice/set-demo{n}/scored-{n}x' for n in (2,6))
NATIVE='compiled kernels ports_smoke ports_video ports_mid ports_timing outliers'.split()
SCORES.extend('transfer/'+s for s in NATIVE)
SCORES.extend('budget_code budget_checks budget_time budget_test budget_case budget_overlay budget_review '
              'budget_mid/photo budget_mid/tracks budget_mid/edges budget_fast/photo budget_fast/tracks '
              'budget_amd/photo budget_amd/tracks curve_fit curve_test curve_photo'.split())
TRANSFER=(0,1000,1177,1331,1526,1527,1600,1602,1605,1610,1615)
BUDGET=(0,1,1000,1149,1177,1425,1526,1527,*range(1600,1620))
BUDGET_FAST=tuple(m for m in BUDGET if m!=1)
BUDGET_MID=tuple(m for m in BUDGET_FAST if m not in (1603,1604))
DERIVED=('development','gpu','outcomes','intervals','regions','additional','learning')
FINAL=(0,149,140,177,141,1000,1149,1140,1176,1177,1141,1201,1203,1204)
PORTS=(0,177,1000,1149,1140,1177,1203)
QUICK={
    '':(0,2,3,4,5,*range(10,19),*range(20,28),*range(30,36)),
    '2':(0,*range(40,49),*range(50,70)),
    '3':(0,*range(70,94)),
    '_exact':(0,78,87,72,74,85,93,*range(94,100)),
    '4':(0,*range(100,113),115,116,117,*range(120,130),135,136,137,*range(140,146)),
    '5':(0,*range(146,179)),
    '6':(0,1000,1149,1140,1176,1177,1141,1146,1148,1170,*range(1200,1217),1181,1183,1184,1191,1193,1194),
}
DEV_TRAIN=[(*range(10,19),*range(20,28)),(*range(40,49),*range(50,65)),tuple(range(70,94)),
           tuple(range(94,100)),(*range(100,113),*range(120,130)),tuple(range(150,170)),(*range(180,190),*range(190,198)),
           tuple(range(300,321)),tuple(range(400,416)),tuple(range(500,515)),tuple(range(518,521))]
PILOTS={'pilot':(*QUICK[''][1:],*QUICK['2'][1:],*range(70,100),*QUICK['4'][1:],1000),
        'pilot5':QUICK['5'][1:],'pilot6':QUICK['6'][1:],'pilot7':tuple(range(300,324)),'pilot8':tuple(range(400,419)),'pilot9':tuple(range(500,521))}
PRIOR='805ac139efcc92e9d477e73daa53fa258c2bfb0ee503995312ea3b2ebbee4968'


def check(test,why):
    if not test:raise ValueError(why)


def table(blob):
    return list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def members():
    return [*SOURCE,*(f'results/{s}.csv' for s in (*SCORES,*DERIVED))]


def files():
    blob=ARCHIVE.read_bytes()
    check((HERE/'records.zip.sha256').read_text().split()==[sha(blob),'records.zip'],'archive digest')
    index=table((HERE/'index.csv').read_bytes())
    data={}
    with ZipFile(io.BytesIO(blob)) as z:
        check(z.namelist()==[r['file'] for r in index]==members(),'unexpected archive inventory')
        for row in index:
            name=row['file']
            raw=z.read(name)
            check(len(raw)==int(row['bytes']) and sha(raw)==row['sha256'],name)
            data[name]=raw
    return data


def groups(rows,keys):
    g={}
    for r in rows:g.setdefault(tuple(r[k] for k in keys.split()),[]).append(r)
    return g


def paired(rows,keys,n,modes,same=''):
    g=groups(rows,keys)
    check(len(g)==n,(keys,len(g),n))
    expected=sorted(modes)
    for k,part in g.items():
        check(sorted(int(v['mode']) for v in part)==expected,(keys,k,'missing/duplicate mode'))
        for field in same.split():
            check(len({v[field] for v in part})==1,(keys,k,field))
    return g


def total(rows,m,key):
    return sum(float(a[key]) for a in rows if int(a['mode'])==m)


def delta(rows,m,key,b=0):
    den=total(rows,b,key)
    return 100*(total(rows,m,key)/den-1) if den else None


def is_sha(d):
    return isinstance(d,str) and len(d)==64 and all(c in '0123456789abcdef' for c in d)


def columns(rows,keys):
    return [tuple(x[k] for k in keys.split()) for x in rows]


def zero(rows,keys):
    for r in rows:
        check(all(float(r[k])==0 for k in keys.split()),(keys,r))


def training(rows):
    images=set()
    for s,start,count in [('ordinary',711000,320),('stress',712000,320),('valid',713000,80),('challenge',714000,80)]:
        data=rows[s]
        check([int(x['seed']) for x in data]==list(range(start,start+count)),s)
        check(all(0<int(x['k'])<int(x['n'])<=6 and is_sha(x['rows_sha256']) for x in data),s)
        current={x['sha256'] for x in data}
        check(len(current)==count and not images&current and all(map(is_sha,current)),s)
        images|=current
        if count==320:
            for prefix in ('detail_','exact_','focus_','refined_','rays_'):
                t=rows[prefix+s]
                key='seed n k sha256'
                check(columns(t,key)==columns(data,key),(s,prefix))
                check(all(is_sha(x['rows_sha256']) for x in t),prefix)
                if prefix!='detail_':
                    zero(t,'over1')
                    check(max(float(x['max_abs']) for x in t)<=1,prefix)
    weights={}; repeats=[f'repeat_{s}' for s in (18421,36791,92143)]
    for name,ids in [*zip(TRAIN,DEV_TRAIN),*((label,(101,150,151,102,121,166,167,122)) for label in repeats)]:
        check(sorted(int(r['mode']) for r in rows[name])==sorted(ids),name)
        for r in rows[name]:
            m=int(r['mode'])
            d,h=int(r['inputs']),int(r['width'])
            expected=(1 if h<0 else d+1 if h==0 else (d+2)*h+1)
            check(int(r['parameters'])==expected and int(r.get('samples',r.get('pairs')))>0,(name,m))
            check(is_sha(r['json_sha256']) and is_sha(r['hlsl_sha256']),(name,m))
            check(int(r['seed'])==(int(name.split('_')[1]) if name in repeats else 7321),name)
            weights[name,m]=r['json_sha256'],r['hlsl_sha256']
    check({(x['table'],int(x['mode'])):(x['json_sha256'],x['hlsl_sha256']) for x in rows['recheck']}==weights,'recheck')
    for i,suffix in enumerate((*DEV,'7','8','9','9b')):
        ids=QUICK[suffix][5:] if not suffix else QUICK[suffix][1:] if suffix=='2' else DEV_TRAIN[i]
        p=rows['parity'+suffix]
        paired(p,'device seed n k',6,ids)
        zero(p,'over1')
        check(all(float(r['max_abs'])<.0001 for r in p),('parity',suffix))
        check(all(sum(int(r['count']) for r in p if int(r['mode'])==m)>0 for m in ids),'inactive parity group')
    for label,ids in [('validation',(0,*QUICK[''][5:])),('validation2',QUICK['2'])]:
        paired(rows[label],'split zone',12,ids,'count')
    check(len(rows['bounds'])==100,'bounds')
    return images


def synthetic(rows,images):
    base=None
    for s in DEV:
        key='screen'+s
        ids=(0,*range(94,100)) if s=='_exact' else QUICK[s]
        data=rows[key]
        paired(data,'split seed n k',80,ids,'sha256 pixels')
        same=[x for x in data if x['mode']=='0']
        if base is None:base=same
        check(base==same,key)
        for split in ('valid','challenge'):
            fields='seed n k sha256'
            check(columns([x for x in same if x['split']==split],fields)==columns(rows[split][:40],fields),key)
    for name,split,first in [('confirm','test',715000),('hard_confirm','hard_test',716000),('novel','novel',717000)]:
        data=rows[name]
        by_scene=groups(data,'split seed')
        check(set(by_scene)=={(split,str(seed)) for seed in range(first,first+96)},name)
        for k,part in by_scene.items():
            n=int(part[0]['n'])
            d=part[0]['sha256']
            check(2<=n<=6 and d not in images and is_sha(d),k)
            images.add(d)
            check(all(int(x['n'])==n and x['sha256']==d for x in part),k)
            check(set(int(x['k']) for x in part)==set(range(1,n)),k)
            paired(part,'k',n-1,FINAL,'pixels lines n_both n_occlusion n_outside n_hidden n_hud n_rim n_edge')
    for name in [*('screen'+s for s in DEV),'confirm','hard_confirm','novel']:
        for r in rows[name]:
            for key,prefix,factor in [('pixels','n_',1),('sse','',3*255**2)]:
                check(sum(int(r[prefix+z]) for z in ('both','occlusion','outside','hidden'))==int(r[key]),(name,key))
                if key=='sse':check(0<=int(r[key])<=int(r['pixels'])*factor,'SSE range')


def measured(rows):
    # Compare with the earlier frozen original and the independent fixed grid control.
    windows=rows['windows']
    check(len(windows)==72 and len(groups(windows,'clip start'))==72,'registered video windows')
    check(all(is_sha(x['decoded_sha256']) for x in windows),'window hashes')
    check(len([r for r in windows if r['span']=='6'])==30,'rapid coverage')
    for name,options in [('checks',(0,1,*QUICK[''][1:])),('integrity',FINAL)]:
        paired(rows[name],'device n',10,options,'width height')
        zero(rows[name],'mid still cut reset')
        check(all((x['width'],x['height'])==('641','357') for x in rows[name]),name)
        if name=='integrity':check(max(int(x['reverse']) for x in rows[name])<=1,'swap discrepancy')
    zero([r for r in rows['checks'] if r['mode']=='1'],'base')
    original=HERE.parent/'route091/records.zip'
    check(sha(original.read_bytes())==PRIOR,'parent experiment digest')
    with ZipFile(original) as z:
        reference={s:table(z.read('results/'+s+'/photo.csv')) for s in ('rapid','amd','reg','library','midpoint')}
        edges=table(z.read('results/midpoint/edges.csv'))
    def comparison(source,dest,keys,m,b):
        def items(data,mode):
            return sorted(columns([r for r in data if int(r['mode'])==mode],keys))
        check(items(dest,m)==items(source,b),('frame regression',m,keys))
    photo_key='clip start n k sse border'
    for suite in SUITES:
        n,t={'midpoint':(252,252),'reg':(378,126),'library':(124,60)}.get(suite,(270,90))
        options=QUICK[suite[5:]] if suite.startswith('quick') else FINAL
        frames=rows[suite+'/photo']
        tracks=rows[suite+'/tracks']
        paired(frames,'clip start n k',n,options,'true_edges')
        paired(tracks,'clip start n',t,options,'count common steps neighbours')
        check(all(0<=float(a['border'])<=float(a['sse']) for a in frames),suite)
        check(all(int(a['common'])<=int(a['valid'])<=int(a['count']) for a in tracks),suite)
        prev=reference.get(suite,reference['rapid'])
        comparison(prev,frames,photo_key,0,0)
        if 1000 in options:comparison(prev,frames,photo_key,1000,105)
        if suite.startswith('quick'):
            for m in set(options)&set(FINAL):
                comparison(rows['rapid/photo'],frames,photo_key,m,m)
    paired(rows['midpoint/edges'],'clip start',252,FINAL,'stable moving')
    for m,b in [(0,0),(1000,105)]:
        comparison(edges,rows['midpoint/edges'],'clip start stable stable_sse moving moving_sse abs_error laplace',m,b)
    a=rows['repeat']
    paired(a,'seed clip start n k',4*270,(0,140,176,177,141),'true_edges')
    for m in (0,140,177,141):
        comparison(rows['rapid/photo'],[x for x in a if x['seed']=='7321'],photo_key,m,m)
    for name,n in [('reference',2),('stream',6)]:
        paired(rows[name],'clip start frame n',210,FINAL,'moving common pairs')
        check(all(int(r['n'])==n for r in rows[name]),name)
    paired(rows['lines_final'],'clip start span n',216,FINAL,'selected shared')
    check(len(rows['segments'])==sum(int(r['shared']) for r in rows['lines_final'] if r['mode']=='0'),'line sample count')
    check(len(rows['library/detail'])==124*len(FINAL),'library edges')
    paired(rows['overlay'],'clip start type n k',60,FINAL,'core fringe ring')
    check(len(groups(rows['overlay'],'type'))==4,'overlay types')
    check(len(rows['review'])==30,'gallery selection')
    for x in rows['review']:
        data=rows['midpoint/photo'] if x['n']=='2' else rows['rapid/photo']
        subset=[r for r in data if all(r[k]==x[k] for k in ('clip','start','n','k'))]
        check(math.isclose(float(x['change']),delta(subset,int(x['mode']),'sse',int(x['peer'])),abs_tol=1e-8),'crop metadata')
    for n in (2,6):
        key=f'practice/set-demo{n}/'
        check(len(rows[key+'image_samples'])==48*(n-1),'sample coverage')
        held=rows[key+'held']
        demo=(0,140,141,177,1000,1140,1141,1177,1203)
        paired(held,'group n k',8*(n-1),demo)
        test=rows[key+f'scored-{n}x']
        paired(test,'group n k',8*(n-1),(0,1177,1203))
        for m in (0,1177,1203):comparison(held,test,'group n k mode sse mae pixels',m,m)
        preview=rows[key+f'preview-{n}x/metrics']
        check(len(preview)==len(demo)*(n-1),'preview coverage')
        for m in demo:
            comparison([x for x in held if x['group']=='0'],preview,'n k sse',m,m)
    paired(rows['practice/set-filetrain/held'],'group n k',8,(0,1177,1203))
    paired(rows['practice/set-procedural/preview/metrics'],'n k',5,(0,1177,1000,1140,1141,1203))
    paired(rows['practice/set-combined/preview/metrics'],'n k',5,(0,1527,1000,1177,1331,1425,1526))
    for part,expected in [('focus',[151,167]),('rays',[304]),('ink',[411]),('glyph',[514,520])]:
        fits=rows['practice/set-combined/fit_'+part]
        check(sorted(int(x['mode']) for x in fits)==expected,part)
    for m in (0,1000,1177):
        comparison(rows['practice/set-procedural/preview/metrics'],rows['practice/set-combined/preview/metrics'],'n k sse',m,m)


def check_native(allrows,prefix,ids,kernels,count):
    rows={key:allrows[prefix+key] for key in NATIVE}
    data=rows['ports_video']
    paired(rows['ports_smoke'],'api index',4,ids)
    zero(rows['ports_smoke'],'baseline_changed still cut mid')
    paired(data,'api index clip start n k',120,ids)
    paired(rows['ports_mid'],'api index clip start n',24,ids)
    check(len(rows['outliers'])==4*len(ids),'outliers')
    for item in rows['outliers']:
        values=[x for x in data if all(x[k]==item[k] for k in ('api','index','mode'))]
        largest=max(values,key=lambda x:(int(x['cross_max']),int(x['cross_abs'])))
        for a,b in [('channels_abs','cross_abs'),('max','cross_max'),('k','k'),('start','start'),('clip','clip')]:
            check(item[a]==largest[b],('outlier',item))
    for k,v in groups(data,'index').items():
        host='rapid' if k[0]=='1' else 'amd'
        suites=(host,) if not prefix else ('budget_amd',) if host=='amd' else ('budget_fast','extra_video')
        known={tuple(x[key] for key in 'clip start n k mode'.split()):x['sse']
               for suite in suites for x in allrows[suite+'/photo']}
        for x in v:
            check(x['d3d11_sse']==known[tuple(x[key] for key in 'clip start n k mode'.split())],'cross-backend repeat')
    compiled=rows['compiled']
    check(len(compiled)==count and len(groups(compiled,'shader format'))==count,'native shaders')
    check(all(is_sha(r['binary_sha256']) and int(r['bytes'])>0 for r in compiled),'compiled digests')
    abi={int(z['mode']):z for z in rows['kernels']}
    check(sorted(abi)==sorted(kernels),'D3D11 kernels')
    check(abi[1000]['grid_sha256']=='9aeecec7ea7027a6267b69fe6bbc1405d309af9a99a39b7988c14f3af7fdf008','grid control')
    for r in compiled:
        m=int(r['mode'])
        code=abi[1000]['grid_sha256'] if m==1000 else abi[m if m in abi else m+1000]['composer_sha256']
        check(code==r['hlsl_sha256'],'backend source parity')
    paired(rows['ports_timing'],'api index clip start n rep',24*40,ids)
    for r in rows['ports_timing']:
        check(r['side']==('stock' if int(r['rep'])%4 in (1,2) else 'lab') and float(r['total'])>0,'timing order')


def native(rows):
    check_native(rows,'',PORTS,FINAL,26)
    check_native(rows,'transfer/',TRANSFER,TRANSFER,56)
    for name,rates,ids in [('matched',(6,),FINAL),('timing',(2,4,6),FINAL),
                           ('extra_time',(6,),RAYS),('ink_time',(6,),INK),('glyph_time',(6,),GLYPH),
                           ('budget_time',(6,),BUDGET)]:
        r=rows[name]
        paired(r,'device clip start n rep',2*6*len(rates)*2*len(ids),ids)
        check({int(x['n']) for x in r}==set(rates),name)
        check(all(float(x['total'])>float(x['fusion'])>0 for x in r),name)
    for name,ids in PILOTS.items():
        paired(rows[name],'device clip start n rep',24,ids)
        for r in rows[name]:
            check(float(r['total'])>0 and float(r['base_total'])>0 and is_sha(r['sha256']),name)



RAYS=(0,301,304,305,308,313,316,317,321,323,1177,*range(1330,1336))
INK=(0,1177,417,404,405,409,410,411,415,*range(1420,1427))
GLYPH=(0,1177,1425,517,510,511,512,513,520,514,504,*range(1521,1529))
GLYPH_MOTION=(0,1177,1425,*range(1521,1529))
GLYPH_SHORT=(0,1177,1425,1523,1525,1526,1527,1528)


def supplemental(rows,images):
    def same(a,b,key):
        for m in set(metrics.modes(a)) & set(metrics.modes(b)):
            def ordered(r):
                return sorted(columns([x for x in r if int(x['mode'])==m],key))
            check(ordered(a)==ordered(b),('replay',m,key))
    def record(t,first,num):
        idx=groups(t,'seed')
        check(set(idx)=={(str(n),) for n in range(first,first+num)},('coverage',first))
        for scene in idx.values():
            h=scene[0]['sha256']
            check(h not in images and is_sha(h) and all(x['sha256']==h for x in scene),h)
            images.add(h)
    def real(label,options,mid=False,peer=None):
        n,t=(252,252) if mid else (378,126) if label=='glyph_reg' else (270,90)
        p=rows[label+'/photo']
        tracks=rows[label+'/tracks']
        paired(p,'clip start n k',n,options,'true_edges')
        paired(tracks,'clip start n',t,options,'count common steps neighbours')
        base='midpoint' if mid else {'glyph_reg':'reg','glyph_amd':'amd','budget_amd':'amd'}.get(label,'rapid')
        fields='clip start n k sse border true_edges missing generated extra'
        same(p,rows[base+'/photo'],fields)
        if peer:same(p,rows[peer+'/photo'],fields)
        if mid:
            paired(rows[label+'/edges'],'clip start',252,options,'stable moving')
            same(rows[label+'/edges'],rows['midpoint/edges'],'clip start stable_sse moving_sse laplace')
    def integrity(label,ids):
        data=rows[label]
        paired(data,'device n',10,ids,'width height')
        zero(data,'mid still cut reset')
        check(max(int(x['reverse']) for x in data)<=1,label)
    s=rows['screen7']
    paired(s,'split seed n k',80,(0,*range(300,324)),'sha256 pixels')
    check([r for r in s if r['mode']=='0']==[r for r in rows['screen'] if r['mode']=='0'],'interior development')
    for s,first in [('extra_fine',718000),('extra_hard',720000)]:
        r=rows[s]
        record(r,first,96)
        for g in groups(r,'seed').values():
            n=int(g[0]['n'])
            paired(g,'k',n-1,RAYS,'pixels n_occlusion n_hud n_edge')
            check({int(x['k']) for x in g}==set(range(1,n)),s)
        for x in r:
            check(sum(int(x[k]) for k in ('both','occlusion','outside','hidden'))==int(x['sse']),s)
    real('quick7',(0,*range(300,324)))
    real('extra_video',RAYS,peer='quick7')
    interior=(0,1177,*range(1330,1336))
    real('extra_mid',interior,True)
    for s,n in [('extra_ref',2),('extra_stream',6)]:
        paired(rows[s],'clip start frame n',210,interior,'moving common pairs')
        check({int(i['n']) for i in rows[s]}=={n},s)
    integrity('integrity7',RAYS)
    for tag,suffix,first,ids,hold,motion in (
        ('ink','8',730000,(0,*range(400,419)),INK,(0,1177,*range(1420,1427))),
        ('glyph','9',740000,(0,*range(500,518)),GLYPH,GLYPH_MOTION)):
        train=rows[tag]
        record(train,first,480)
        zero(train,'over1')
        check(len(train)==480 and all(is_sha(r['rows_sha256']) and int(r['count'])>0 for r in train),tag)
        for step,split,n in [(1,'dev',80),(2,'test',96),(3,'other',96)]:
            source=rows['screen'+suffix] if split=='dev' else rows[tag+'_test']
            part=[r for r in source if r['split']==split]
            record(part,first+1000*step,n)
            paired(part,'seed n k',n,ids if step==1 else hold,'sha256 n_background n_core n_fringe n_moving n_fade')
            for r in part:
                check(sum(int(r[k]) for k in ('background','core','fringe','moving','fade'))==int(r['sse']),split)
        integrity(tag+'_checks',hold)
        real('quick'+suffix,ids)
        real(tag+'_video',hold,peer='quick'+suffix)
        real(tag+'_mid',motion,True)
        paired(rows[tag+'_overlay'],'clip start type n k',60,hold,'core fringe ring')
        case=rows[tag+'_case']
        paired(case,'clip start col row n k',1,motion,'text_pixels ring_pixels')
        check(all(int(r['text_pixels'])==2056 and 0<=int(r['bad'])<=2056 for r in case),tag)
        mid=[x for x in rows[tag+'_mid/photo'] if x['clip']=='showcase-6' and x['start']=='1287']
        same(mid,case,'clip start mode sse')
    paired(rows['screen9b'],'seed n k',80,(0,518,519,520),'sha256 n_background n_core n_fringe n_moving n_fade')
    same(rows['screen9b'],rows['screen9'],'seed n k sha256 sse core fringe background')
    real('quick9b',(0,518,519,520),peer='glyph_video')
    for task in ('glyph_reg','glyph_amd'):real(task,GLYPH_SHORT)
    for s,n in [('glyph_ref',2),('glyph_stream',6)]:
        paired(rows[s],'clip start frame n',210,GLYPH_SHORT,'moving common pairs')
        check({int(i['n']) for i in rows[s]}=={n},s)
    same(rows['ink_overlay'],rows['glyph_overlay'],'clip start type n k core_sse fringe_sse ring_sse')
    same(rows['ink_case'],rows['glyph_case'],'mode text ring crop sse bad')
    risk=rows['risk']
    paired(risk,'clip start n k col row',1,sorted(set(GLYPH_MOTION)|{417,*range(1420,1427)}))
    rapid=groups(rows['quick8/photo'],'clip start n k')
    worst=max(rapid,key=lambda k:delta(rapid[k],417,'sse'))
    check(columns(risk,'clip start n k')[0]==worst,'worst frame')
    for n in ('quick8','ink_video','glyph_video'):
        same(risk,groups(rows[n+'/photo'],'clip start n k')[worst],'mode sse')
    real('budget_fast',BUDGET_FAST,peer='glyph_video')
    real('budget_amd',(*TRANSFER,1149,1601),peer='glyph_amd')
    real('budget_mid',BUDGET_MID,True,peer='glyph_mid')
    integrity('budget_checks',BUDGET)
    zero([r for r in rows['budget_checks'] if r['mode']=='1'],'base')
    paired(rows['budget_case'],'clip start n k col row',1,BUDGET_FAST,'text_pixels ring_pixels')
    paired(rows['budget_overlay'],'clip start type n k',60,BUDGET_FAST,'core fringe ring')
    same(rows['budget_overlay'],rows['glyph_overlay'],'clip start type n k core_sse fringe_sse ring_sse')
    same(rows['budget_case'],rows['glyph_case'],'mode text ring crop sse bad')
    same(rows['budget_case'],[x for x in rows['budget_mid/photo'] if x['clip']=='showcase-6'
                               and x['start']=='1287'],'mode sse')
    gallery=rows['budget_review']
    check(len(gallery)==50 and len(groups(gallery,'cohort mode peer'))==10,'supplemental review')
    for x in gallery:
        name=x['cohort']+('_mid' if x['n']=='2' else '_fast' if x['cohort']=='budget' else '_video')
        sample=[r for r in rows[name+'/photo'] if all(r[k]==x[k] for k in ('clip','start','n','k'))]
        check(math.isclose(float(x['change']),delta(sample,int(x['mode']),'sse',int(x['peer'])),
                           abs_tol=1e-8),'supplemental gallery')
    for key,first in [('thin',745000),('noisy',746000)]:
        r=[x for x in rows['budget_test'] if x['split']==key]
        record(r,first,96)
        paired(r,'seed n k',96,BUDGET_FAST,'sha256 n_core n_fringe n_moving')
    for label in ('budget_test','curve_test'):
        for x in rows[label]:
            check(sum(int(x[k]) for k in ('background','core','fringe','moving','fade'))==int(x['sse']),label)
    codes=rows['budget_code']
    paired(codes,'phase',2,BUDGET)
    zero(codes,'new_warnings')
    for (phase,),r in groups(codes,'phase').items():
        check(all(is_sha(x['sha256']) and int(x['slots'])>0 for x in r),'compiled code')
        check(len({x['sha256'] for x in r if int(x['mode']) in (0,1,1000)})==1,phase)
        check(total(r,1615,'load')==total(r,0,'load')<total(r,1425,'load'),phase)
    record(rows['curve_test'],747000,96)
    paired(rows['curve_test'],'seed n k',96,(0,*range(700,732)),'sha256 n_core n_fringe n_moving')
    paired(rows['curve_photo'],'clip start n k',30,(0,*range(700,732)))
    f=rows['curve_fit']
    check(sorted(int(x['mode']) for x in f)==list(range(700,732)),'curve ids')
    check(set(groups(f,'count seed head'))=={(str(c),str(s),str(m)) for c in (24,96,240,480)
          for s in (7321,18421,36791,92143) for m in (520,514)},'curve design')
    for x in f:
        check(is_sha(x['json_sha256']) and is_sha(x['hlsl_sha256']),'curve checksums')
        if x['count']=='480' and x['seed']=='7321':
            old=next(z for z in rows['recheck'] if z['mode']==x['head'])
            check(x['json_sha256']==old['json_sha256'] and x['hlsl_sha256']==old['hlsl_sha256'],'fit repeat')
            base='quick9' if x['head']=='514' else 'quick9b'
            a=[dict(t,mode=x['head']) for t in rows['curve_photo'] if t['mode']==x['mode']]
            same(a,[t for t in rows[base+'/photo'] if t['n']=='2'],'clip start n k sse border')
    check(not set(groups(rows['ink_overlay'],'clip start'))&set(groups(rows['overlay'],'clip start')),'overlay roster')


def verify_rows(data):
    images=training(data)
    synthetic(data,images)
    measured(data)
    supplemental(data,images)
    native(data)
    check(all(is_sha(x['sha256']) for x in data['sources']),'source hashes')
    check(all(name in data for name in SCORES),'incomplete archive')
    check(len(set(members()))==len(members()),'duplicate members')
    for key in ('demo2','demo6','filetrain'):
        pref=f'practice/set-{key}/'
        for r in data[pref+'image_samples']:
            check(is_sha(r['key']) and is_sha(r['sha256']),key)
        for family in ('focus','refined'):
            for r in data[pref+'fit_'+family]:
                check(is_sha(r['json_sha256']) and is_sha(r['hlsl_sha256']),key)
    for name in ('fit_focus','fit_refined'):
        for r in data['practice/set-filetrain/'+name]:
            match=[t for t in data['practice/set-demo2/'+name] if t['mode']==r['mode']]
            check(len(match)==1 and match[0]['json_sha256']==r['json_sha256'],'cache reproducibility')
    print(f"Checked {len(images)} source sets, {len(data['windows'])} video windows, "
          f"{len(data['recheck'])} weight exports and {len(data['compiled'])+len(data['transfer/compiled'])} native kernel records.",flush=True)


def decode(blobs):
    rows={}
    for s in SCORES:
        raw=blobs['results/'+s+'.csv']
        r=table(raw)
        check(bool(r) and None not in r[0],s)
        for item in r:
            check(None not in item and None not in item.values(),s)
        rows[s]=r
    return rows


def compare_tables(raw,recalculated,k):
    if raw==recalculated:return
    a,b=table(raw),table(recalculated)
    check(len(a)==len(b),k)
    for i,(x,y) in enumerate(zip(a,b)):
        check(x.keys()==y.keys(),k)
        for f in x:
            if x[f]!=y[f]:
                check(math.isclose(float(x[f]),float(y[f]),abs_tol=2e-8,rel_tol=1e-10),(k,i,f))


def pack(blob):
    # All paths come from this file, never from an untrusted archive entry.
    check(set(blob)==set(members()),'inventory')
    temp=ARCHIVE.with_suffix('.zip.new')
    with ZipFile(temp,'w') as z:
        for name in members():
            info=ZipInfo(name,(2026,12,30,0,0,0))
            info.create_system=0
            z.writestr(info,blob[name],compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(temp) as z:
        check(z.namelist()==members() and all(z.read(n)==blob[n] for n in members()),'read after write')
    listing=metrics.table('file bytes sha256',([name,len(blob[name]),sha(blob[name])] for name in members()))
    temp.replace(ARCHIVE)
    (HERE/'index.csv').write_bytes(listing)
    (HERE/'records.zip.sha256').write_bytes((sha(ARCHIVE.read_bytes())+'  records.zip\n').encode())
    check(files()==blob,'archive round trip')
    print('Saved',len(blob),'files in',ARCHIVE)


def report(rows,derived,detail):
    for tag,opts in [('rapid',FINAL),('glyph_video',GLYPH_MOTION),('extra_video',(1177,1330,1331,1332,1333)),
                     ('budget_fast',BUDGET_FAST)]:
        a,b=rows[tag+'/photo'],rows[tag+'/tracks']
        print(tag,'mode, RGB SSE %, border SSE %, local distortion %, frames worse by >0.5%')
        for m in opts:
            if not m or (not detail and m not in (1000,1149,1177,1331,1526,1527,1600,1605,1610)):continue
            print(m,*(f'{v:+.4f}' for v in [delta(a,m,'sse'),delta(a,m,'border'),delta(b,m,'distortion')]),
                  metrics.tail(a,m)[3])
    times=table(derived['gpu'])
    print('6x GPU milliseconds per batch, median / p95 / median paired difference')
    for t in times:
        if t['suite'] not in ('matched','glyph_time','extra_time','ink_time','budget_time',
                               'd3d12','vk','transfer/d3d12','transfer/vk'):continue
        if not detail:
            keep={'matched':(1149,1177),'extra_time':(1331,),'glyph_time':(1527,),
                  'budget_time':(1600,1605,1610),'transfer/d3d12':(1527,1600),'transfer/vk':(1527,1600)}
            if int(t['mode']) not in keep.get(t['suite'],()):continue
        print(t['suite'],t['device'],t['mode'],*(f"{float(t[k]):.4f}" for k in ['median_ms','p95_ms','paired_ms']))
    if detail:
        for name in ('regions','intervals','additional','learning'):
            print(name)
            print(derived[name].decode().strip())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--detail',action='store_true',help='Show regional and paired estimates')
    p.add_argument('--report',type=Path,help='Write a local standalone comparison page from the verified data')
    p.add_argument('--unpack',type=Path,help='Extract verified members into an empty directory')
    p.add_argument('--pack',action='store_true',help='Rebuild after a full lab run using unpacked sources')
    p.add_argument('--work',action='store_true',help='Check an existing full local run instead of the archive')
    cfg=p.parse_args()
    if cfg.pack or cfg.work:
        src=HERE if (HERE/'run.py').exists() else WORK/'experiments/visibility091'
        blobs={name:(src/name).read_bytes() for name in SOURCE}
        blobs.update({'results/'+s+'.csv':(WORK/(s+'.csv')).read_bytes() for s in SCORES})
    else:
        blobs=files()
    rows=decode(blobs)
    verify_rows(rows)
    derived=metrics.derived(rows,FINAL)
    check(set(derived)==set(DERIVED),'derived inventory')
    for name,raw in derived.items():
        k='results/'+name+'.csv'
        if cfg.pack or cfg.work:
            blobs[k]=raw
            (WORK/(name+'.csv')).write_bytes(raw)
        else:compare_tables(blobs[k],raw,name)
    if cfg.report:
        if cfg.report.suffix.lower()!='.html':p.error('--report expects an .html path')
        template=blobs['dashboard.html'].decode('utf8')
        if not all((cfg.report.parent/name).is_file() for name in ('compare.html','more.html','ink.html')):
            template=template[:template.index('<nav>')]+template[template.index('</nav>')+6:]
        html=metrics.dashboard(rows,derived,template)
        if cfg.report.exists() and b'<!-- visibility091 results -->' not in cfg.report.read_bytes()[:2048]:
            p.error('Choose a new output or the existing results page')
        cfg.report.parent.mkdir(parents=True,exist_ok=True)
        cfg.report.write_bytes(html)
        print('Wrote',cfg.report)
    if cfg.pack:pack(blobs)
    if cfg.unpack:
        dest=cfg.unpack.resolve()
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
            p.error('Choose a new or empty folder')
        for name,blob in blobs.items():
            target=dest/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with target.open('xb') as f:f.write(blob)
        print('Unpacked',dest)
    report(rows,derived,cfg.detail)
    print(f'OK. Recomputed {len(derived)} summary tables from {sum(map(len,rows.values()))} rows.')


if __name__=='__main__':
    main()
