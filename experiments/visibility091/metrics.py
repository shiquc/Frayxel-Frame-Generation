"""Report paired relative errors, uncertainty by independent clip or scene, and changes in tails."""
from collections import defaultdict
from statistics import median
from random import Random
import math
import csv
import io
from pathlib import Path

def groups(rows,keys):
    g=defaultdict(list)
    for r in rows:
        g[tuple(r[k] for k in keys.split())].append(r)
    return g


def total(rows,m,k):
    return sum(float(a[k]) for a in rows if int(a['mode'])==m)


def pct(a,b):
    return 100*(a/b-1) if b else None


def relative(rows,m,k,b=0):
    return pct(total(rows,m,k),total(rows,b,k))


def quantile(v,q):
    a=sorted(v)
    j=(len(a)-1)*q
    i=int(j)
    return a[i]+(j-i)*(a[min(i+1,len(a)-1)]-a[i])


def modes(rows):
    return sorted({int(r['mode']) for r in rows})


def pairs(rows,unit,key,mode,base=0):
    out=[]
    for name,r in sorted(groups(rows,unit).items()):
        out.append((total(r,mode,key),total(r,base,key)))
    return out


def statistics(vals,reps=4096):
    # Paired cluster resampling: preserve all windows, phases and factors of a clip.
    rng=Random(10923)
    size=len(vals)
    a,b=map(sum,zip(*vals))
    result=pct(a,b)
    if result is None:return [None]*5
    loocv=[pct(a-u,b-v) for u,v in vals if b>v]
    draw=[]
    for _ in range(reps):
        x=y=0
        for u,v in rng.choices(vals,k=size):
            x+=u
            y+=v
        if y:draw.append(pct(x,y))
    return [result,quantile(draw,.025),quantile(draw,.975),min(loocv,default=None),max(loocv,default=None)]


def tail(rows,mode,base=0):
    by=groups(rows,'clip start n k')
    delta=[relative(x,mode,'sse',base) for x in by.values()]
    y=[v for v in delta if v is not None]
    return [len(delta),len(y),sum(v<0 for v in y),sum(v>.5 for v in y),sum(v>1 for v in y),
            median(y),quantile(y,.95),min(y),max(y)]


def table(header,rows):
    output=io.StringIO(newline='')
    w=csv.writer(output,lineterminator='\n')
    w.writerow(header.split())
    for row in rows:
        w.writerow([f'{v:.9f}' if isinstance(v,float) else v for v in row])
    return output.getvalue().encode('utf8')


def development(data):
    for suffix in ('','2','3','_exact','4','5','6','7'):
        name='quick'+suffix
        a=data[name+'/photo']
        b=data[name+'/tracks']
        c=data['screen'+suffix]
        p=groups(a,'clip start n k')
        for m in modes(c):
            if m==0:continue
            v=[relative(c,m,k) for k in ('sse','occlusion','outside','hud','rim','missing','extra')]
            for rows,k in [(a,'sse'),(a,'border'),(a,'missing'),(a,'extra'),(b,'distortion')]:
                v.append(relative(rows,m,k))
            yield [name,m,*v,*tail(a,m)]


def gpu_times(data):
    for name in ('pilot','pilot5','pilot6','pilot7','pilot8','pilot9'):
        for (device,mode),r in groups(data[name],'device mode').items():
            test=[float(x['total']) for x in r]
            baseline=[float(x['base_total']) for x in r]
            yield [name,device,mode,6,len(r),median(baseline),median(test),quantile(test,.95),
                   median(x-y for x,y in zip(test,baseline)),quantile(baseline,.95),
                   quantile([x-y for x,y in zip(test,baseline)],.95)]
    for name in ('matched','timing','extra_time','ink_time','glyph_time','budget_time'):
        for (device,n),r in groups(data[name],'device n').items():
            p=groups(r,'clip start rep')
            for m in modes(r):
                test=[total(v,m,'total') for v in p.values()]
                base=[total(v,0,'total') for v in p.values()]
                yield [name,device,m,n,len(test),median(base),median(test),quantile(test,.95),
                       median(x-y for x,y in zip(test,base)),quantile(base,.95),
                       quantile([x-y for x,y in zip(test,base)],.95)]
    for prefix in ('','transfer/'):
        for (api,device,mode),r in groups(data[prefix+'ports_timing'],'api device mode').items():
            lab=[float(x['total']) for x in r if x['side']=='lab']
            base=[float(x['total']) for x in r if x['side']=='stock']
            dif=[]
            for clip,collection in groups(r,'clip start').items():
                for i in range(0,len(collection),4):
                    abba=collection[i:i+4]
                    a,b,c,d=[float(x['total']) for x in abba]
                    dif.extend([a-b,d-c])
            yield [prefix+api,device,mode,6,len(lab),median(base),median(lab),quantile(lab,.95),median(dif),quantile(base,.95),quantile(dif,.95)]


def dev_table(data):
    return table('suite mode synthetic_sse occ outside hud rim missing extra rapid_sse border border_missing border_extra '
                 'distortion frames valid improved worse_half worse_one median p95 best worst',development(data))


def time_table(data):
    return table('suite device mode n samples baseline_ms median_ms p95_ms paired_ms base_p95_ms paired_p95_ms',gpu_times(data))


def outcomes(data,final):
    """Keep natural task units and per-clip diagnostics distinct from per-frame sums."""
    for name in ('rapid','amd','reg','library','midpoint'):
        photo=data[name+'/photo']
        tracks=data[name+'/tracks']
        for m in final:
            if m==0:continue
            q=[relative(photo,m,k) for k in ('sse','border','missing','extra')]
            t=[relative(tracks,m,k) for k in ('acceleration','distortion')]
            yield [name,m,*q,*t,*tail(photo,m)]


def outcome_table(data,final):
    return table('suite mode sse border missing extra acceleration distortion frames valid improved '
                 'worse_half worse_one median p95 best worst',(*outcomes(data,final),*extra_outcomes(data)))


def intervals(data):
    comparisons=[(1177,b) for b in (0,1000,1140,1149,1203)]+[(177,149),(177,140),(1203,1201)]
    for suite,fields in [('rapid/photo','sse border missing extra'),('rapid/tracks','distortion'),
                         ('amd/photo','sse'),('midpoint/photo','sse missing extra'),
                         ('midpoint/edges','stable_sse moving_sse'),('lines_final','bend penalty'),
                         ('reference','relative'),('stream','relative'),('reg/photo','sse'),
                         ('library/photo','sse'),('confirm','outside hud'),('hard_confirm','outside hud'),
                         ('novel','outside hud')]:
        rows=data[suite]
        unit='seed' if 'seed' in rows[0] else 'clip'
        for k in fields.split():
            for mode,base in comparisons:
                # The candidate is fixed before confirmation. Additional pairs describe controls.
                if (mode!=1177 or base not in (0,1149)) and k not in ('sse','distortion','relative'):continue
                ab=pairs(rows,unit,k,mode,base)
                yield [suite,k,mode,base,unit,len(ab),*statistics(ab)]


def interval_table(data):
    return table('suite field mode base unit clusters percent p025 p975 leave_min leave_max',intervals(data))


def derived(data,final):
    return {'development':dev_table(data),'gpu':time_table(data),
            'outcomes':outcome_table(data,final),'intervals':interval_table(data),
            'regions':region_table(data),'additional':secondary_table(data),'learning':curve_table(data)}


def regional(data):
    """Precompute all fixed comparisons, without combining differently sampled masks."""
    for label in ('screen8','screen9','screen9b','ink_test','glyph_test','budget_test'):
        for (split,),r in groups(data[label],'split').items():
            for m in modes(r):
                if not m:continue
                fields='sse core fringe moving fade background halo missing extra'.split()
                yield [label,split,m,0,*[relative(r,m,k) for k in fields]]
                if m>1177:yield [label,split,m,1177,*[relative(r,m,k,1177) for k in fields]]


def region_table(data):
    return table('suite split mode base sse core fringe moving fade background halo missing extra',regional(data))


def secondary(data):
    plan=[
        ('extra',[(1331,1330),(1331,1177),(1333,1332),(1333,1177)]),
        ('ink',[(1422,1421),(1425,1424),(1425,1177),(1426,1177)]),
        ('glyph',[(1527,b) for b in (0,1177,1425,1526)]+[(1525,1524),(1523,1522)])]
    for family,comparisons in plan:
        tasks=[(family+'_video/photo','sse missing extra'),(family+'_video/tracks','distortion'),
               (family+'_mid/photo','sse'),(family+'_mid/edges','stable_sse moving_sse')]
        if family in ('extra','glyph'):
            tasks.extend([(family+'_ref','relative'),(family+'_stream','relative')])
        if family=='glyph':tasks.extend([('glyph_amd/photo','sse'),('glyph_reg/photo','sse')])
        if family=='extra':
            tasks.extend([('extra_fine','occlusion missing'),('extra_hard','occlusion missing')])
        else:
            tasks.extend([(family+'_test','core fringe background moving')])
        for suite,fields in tasks:
            rows=data[suite]
            unit='seed' if 'seed' in rows[0] else 'clip'
            splits=groups(rows,'split') if suite.endswith('_test') else {('all',):rows}
            for (split,),r in splits.items():
                opts=set(modes(r))
                for key in fields.split():
                    for m,b in comparisons:
                        if not {m,b}<=opts:continue
                        if m!=1527 and key in ('missing','extra','moving','moving_sse'):continue
                        ab=pairs(r,unit,key,m,b)
                        yield [suite,split,key,m,b,unit,len(ab),*statistics(ab)]


def secondary_table(data):
    return table('suite split field mode base unit clusters percent p025 p975 leave_min leave_max',
                 (*secondary(data),*placements(data)))


def extra_outcomes(data):
    for name in ('quick8','quick9','quick9b','extra_video','extra_mid','ink_video','ink_mid',
                 'glyph_video','glyph_mid','glyph_reg','glyph_amd','budget_fast','budget_amd','budget_mid'):
        opts=modes(data[name+'/photo'])
        for m in opts:
            if not m:continue
            photo,tracks=data[name+'/photo'],data[name+'/tracks']
            q=[relative(photo,m,k) for k in ('sse','border','missing','extra')]
            t=[relative(tracks,m,k) for k in ('acceleration','distortion')]
            yield [name,m,*q,*t,*tail(photo,m)]


def placements(data):
    for label,fields in [('budget_fast/photo','sse'),('budget_fast/tracks','distortion'),
                         ('budget_amd/photo','sse'),('budget_mid/photo','sse'),
                         ('budget_mid/edges','stable_sse'),('budget_test','core fringe background')]:
        sections=groups(data[label],'split') if label=='budget_test' else {('all',):data[label]}
        for (split,),rows in sections.items():
            unit='seed' if 'seed' in rows[0] else 'clip'
            opts=set(modes(rows))
            for m,b in ((1600,1149),(1600,1177),(1602,1149),(1605,1527),(1610,1527),(1615,1425)):
                if not {m,b}<=opts:continue
                for k in fields.split():
                    values=pairs(rows,unit,k,m,b)
                    yield [label,split,k,m,b,unit,len(values),*statistics(values)]


def curve_table(data):
    def values():
        for r in data['curve_fit']:
            m=int(r['mode'])
            a=data['curve_test']
            b=data['curve_photo']
            yield [m,r['count'],r['head'],r['seed'],r['samples'],r['fit_s'],
                   *(relative(a,m,k) for k in ['sse','core','fringe','background','moving','missing','extra']),
                   relative(b,m,'sse'),relative(b,m,'border')]
    return table('mode count head seed samples fit_s sse core fringe background moving missing extra '
                 'video_sse video_border',values())


def dashboard(rows,derived,template):
    """Build an offline viewer from measured summaries. All image pages stay local."""
    import json
    def tab(name):
        return list(csv.DictReader(io.StringIO(derived[name].decode())))
    times=tab('gpu')
    quality=tab('outcomes')
    def num(x):
        return round(float(x),6) if x is not None and x!='' else None
    def time(k):
        return [num(k[t]) for t in ('paired_ms','median_ms','p95_ms','paired_p95_ms')]
    panels=[]
    settings=[
        ('基础组合','rapid','midpoint','matched',1177),
        ('内部遮挡','extra_video','extra_mid','extra_time',1331),
        ('彩色笔画','ink_video','ink_mid','ink_time',1425),
        ('高色度笔画','glyph_video','glyph_mid','glyph_time',1527),
        ('推理位置','budget_fast','budget_mid','budget_time',1600)]
    for title,fast,mid,name,default in settings:
        if not any(x['suite']==name for x in times):continue
        entries=[]
        for m in modes(rows[fast+'/photo']):
            if m==0:continue
            def find(s):
                return next((r for r in quality if r['suite']==s and int(r['mode'])==m),None)
            p=find(fast)
            t=find(mid)
            edges=rows[mid+'/edges']
            values=[num(p[k]) for k in ['distortion','sse','border','missing','extra']]
            values.extend([num(t['sse']),num(relative(edges,m,'stable_sse')),
                           num(relative(edges,m,'moving_sse'))] if t else [None]*3)
            gpu={}
            for prefix in ['NVIDIA','AMD']:
                matches=[r for r in times if r['suite']==name and r['device'].startswith(prefix) and int(r['mode'])==m]
                if len(matches)!=1:raise ValueError((m,name,prefix,'timing not found'))
                gpu[prefix]=time(matches[0])
            entries.append(dict(mode=m,error=values,better=int(p['improved']),worse=int(p['worse_half']),
                                worst=num(p['worst']),gpu=gpu))
        panels.append(dict(title=title,rows=entries,default=default))
    native=[]
    for row in times:
        if row['suite'] in ('d3d12','vk','transfer/d3d12','transfer/vk'):
            native.append(dict(device='NVIDIA' if row['device'].startswith('NVIDIA') else 'AMD',
                               api=row['suite'],mode=int(row['mode']),time=time(row)))
    obj=json.dumps(dict(groups=panels,native=native),ensure_ascii=False,separators=(',',':'),allow_nan=False)
    if template.count('/*SUMMARY*/')!=1:raise ValueError('dashboard placeholder')
    return template.replace('/*SUMMARY*/',obj).encode('utf8')
