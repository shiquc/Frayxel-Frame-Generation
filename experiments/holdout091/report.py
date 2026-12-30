"""Tabulate per-game, pooled and paired results of the cross-fitted estimators."""
from collections import defaultdict
import csv
import io
import json
import statistics as st

from design import GROUPS, TIMED, SHAPES, windows, shape, MOTION, LABELS, FOLLOW, NATIVE

FIELDS = ('sse','distortion','border','missing','extra','stable_sse','moving_sse','high_sse',
          'abs_error','laplace','acceleration')
STAT = 'suite game mode shape frames '+' '.join(FIELDS)+' improved worse_half worse_one worst'
TIMES = 'series device mode median_ms p95_ms cost_ms vs_shape_ms p95_cost_ms batches'
COMPARE = 'suite mode peer metric games pooled median wins losses best worst drop_min drop_max'


def table(header,rows):
    out = io.StringIO(newline='')
    w = csv.writer(out,lineterminator='\n')
    w.writerow(header.split())
    for row in rows:
        w.writerow(f'{v:.9f}' if isinstance(v,float) else v for v in row)
    return out.getvalue().encode('utf8')


def quantile(values, p):
    data = sorted(values)
    pos = (len(data)-1)*p
    lo = int(pos)
    return data[lo]+(pos-lo)*(data[min(lo+1,len(data)-1)]-data[lo])


def pct(a,b):
    return 100*(a/b-1) if b else None


def games(data,suite):
    names = {c:game for _,game,c,*_ in windows()}
    stats = defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
    errors = defaultdict(lambda:defaultdict(list))
    for block in ('photo','tracks','edges'):
        items = data[suite+'/'+block]
        fields = [k for k in FIELDS if k in items[0]]
        for x in items:
            m = int(x['mode'])
            for name in ('all',names[x['clip']]):
                rec = stats[name][m]
                for k in fields:
                    rec[k] += float(x[k])
                if block=='photo':
                    errors[name][m].append(int(x['sse']))
    return stats,errors


def relative(stats,errors,suite):
    for name,items in stats.items():
        base = errors[name][0]
        for m,record in sorted(items.items()):
            current = errors[name][m]
            diffs = [pct(a,b) for a,b in zip(current,base) if b]
            yield [suite,name,m,shape(m),len(base),*(pct(record[k],items[0][k]) for k in FIELDS),
                   sum(a<b for a,b in zip(current,base)),
                   sum(200*a>201*b for a,b in zip(current,base)),
                   sum(100*a>101*b for a,b in zip(current,base)),max(diffs,default=None)]


def pairs(stats,suite,ids):
    changes = [(m+g,m) for m in SHAPES for g in (2000,4000)]
    changes += [(m+4000,m+2000) for m in SHAPES]
    changes += [(g+m,g+b) for m,b in ((1177,1140),(1177,1602),(1177,1600),(1527,1526),
              (1610,1527),(1527,1177)) for g in (0,2000,4000)]
    changes += [(m,b) for m in (7527,9527) for b in (1527,3527)]
    changes += [(m,1149) for m in (1600,3600,5600,1177,3177,5177)]
    changes += [(m,b) for m in (7526,10526,12526,14526) for b in (7526,1526) if m!=b]
    changes += [(m,b) for m in (7527,10527,12527,14527) for b in (m-1,7527,1527,1177) if m!=b]
    for m in LABELS:
        changes.extend([(m,1149),(m,1527),(m,7526)])
        if m%2==1 and m<20014:
            changes.append((m,m-1))
    changes = list(dict.fromkeys(changes))
    for m,b in changes:
        if m not in ids or b not in ids:
            continue
        for k in FIELDS:
            values = [(v[m][k],v[b][k]) for g,v in stats.items() if g!='all' and v[b][k]]
            if len(values)<2:
                continue
            a0,b0 = stats['all'][m][k],stats['all'][b][k]
            effects = [pct(a,b) for a,b in values]
            drops = [pct(a0-a,b0-b) for a,b in values if b<b0]
            if not drops:
                continue
            yield [suite,m,b,k,len(values),pct(a0,b0),st.median(effects),sum(v<0 for v in effects),
                   sum(v>0 for v in effects),min(effects),max(effects),min(drops),max(drops)]


def timings(data,follow=False):
    ids = FOLLOW if follow else TIMED
    key_name = "limit_time" if follow else "timing"
    by_device = defaultdict(lambda:defaultdict(dict))
    for x in data[key_name]:
        key = x['clip'],x['start'],x['rep']
        by_device[x['device']][key][int(x['mode'])] = float(x['total'])
    for label,blocks in by_device.items():
        for m in ids:
            raw = [p[m] for p in blocks.values()]
            inc = [p[m]-p[0] for p in blocks.values()]
            match = [p[m]-p[shape(m)] for p in blocks.values()] if shape(m) in ids and (not follow or m<20000) else None
            yield [key_name,label,m,st.median(raw),quantile(raw,.95),st.median(inc),
                   st.median(match) if match else None,quantile(inc,.95),len(raw)]


def per_scene(data):
    for key,ids in (('timing',TIMED),('limit_time',FOLLOW)):
        blocks = defaultdict(lambda:defaultdict(dict))
        for x in data[key]:
            group = x['device'],x['clip'],int(x['start']),int(x['fold'])
            blocks[group][int(x['rep'])][int(x['mode'])] = float(x['total'])
        for (device,clip,start,fold),reps in blocks.items():
            for m in ids:
                times = [a[m] for a in reps.values()]
                costs = [a[m]-a[0] for a in reps.values()]
                yield [key,device,clip,start,fold,m,st.median(times),quantile(times,.95),
                       st.median(costs),quantile(costs,.95),len(times)]


def temporal(data,follow=False):
    prefix = "limit_" if follow else ""
    ids = FOLLOW if follow else MOTION
    names = {c:g for _,g,c,*_ in windows()}
    bins = defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
    specs = {'reference':('relative','over3','total'),'stream':('relative','over3','total'),
             'lines':('bend','overhalf','penalty','contrast','shared')}
    for label,fields in specs.items():
        for x in data[prefix+label]:
            for g in (names[x['clip']],'all'):
                rec = bins[g][int(x['mode'])]
                for f in fields:
                    rec[label+f] += float(x[f])
    for name,q in bins.items():
        for m in ids:
            r = q[m]
            rel = lambda k:pct(r[k],q[0][k])
            yield ['limits' if follow else 'main',name,m,rel('referencerelative'),rel('streamrelative'),int(r['referenceover3']),
                   int(r['streamover3']),rel('referencetotal'),rel('streamtotal'),
                   rel('linesbend'),int(r['linesoverhalf']),int(r['linesshared']),
                   rel('linespenalty'),rel('linescontrast')]


def sampling(data):
    bins = defaultdict(lambda:defaultdict(float))
    for fold in range(1,10):
        for x in data[f'balance/{fold}-test']:
            dest = bins[x['scheme'],x['head'],x['seed'],x['gap']]
            for k in ('samples','before','after','worse','better','gain','harm'):
                dest[k] += float(x[k])
    for key,v in bins.items():
        yield [*key,int(v['samples']),pct(v['after'],v['before']),v['gain']/v['samples'],
               int(v['better']),int(v['worse']),100*v['harm']/v['before']]


def safety(data):
    rows = data['limit_synth']
    samples = data['limit_samples']
    fields = ('sse','core','fringe','moving','background','missing','extra')
    for m in sorted(set(int(r['mode']) for r in rows)):
        current = [x for x in rows if int(x['mode'])==m]
        control = [x for x in rows if x['mode']=='0']
        result = [m]
        for k in fields:
            result.append(pct(sum(int(x[k]) for x in current),sum(int(x[k]) for x in control)))
        for gap in ('2','6'):
            r = [x for x in samples if int(x['mode'])==m and x['gap']==gap]
            if r:
                before = sum(float(x['before']) for x in r)
                result += [pct(sum(float(x['after']) for x in r),before),
                           100*sum(float(x['positive']) for x in r)/before]
            else:
                result += [None,None]
        yield result


def native(data):
    rows = data['native_video']
    for api,device in sorted(set((x['api'],x['device']) for x in rows)):
        def choose(name):
            return [x for x in data[name] if x['api']==api and x['device']==device]
        video,mid,timing = (choose(k) for k in ('native_video','native_mid','native_time'))
        six = [x for x in video if x['set']=='six']
        for m in NATIVE:
            def picked(x):
                return int(x['mode'])==m
            def change(rows,key='sse'):
                return pct(sum(int(x[key]) for x in rows if picked(x)),
                           sum(int(x[key]) for x in rows if x['mode']=='0'))
            group = [x for x in timing if picked(x)]
            raw = [float(x['total']) for x in group if x['side']=='lab']
            contrast = defaultdict(float)
            for x in group:
                sign = 1 if x['side']=='lab' else -1
                contrast[x['clip'],x['start'],int(x['rep'])//4] += sign*float(x['total'])*.5
            crops = []
            for case in ('0','1','2'):
                q = [x for x in video if x['set']==case and x['crop_sse']]
                crops += [change(q),change(q,'crop_sse')]
            values = [x for x in six if picked(x)]
            yield [api,device,m,change(six),change(mid),*crops,st.median(raw),quantile(raw,.95),
                   st.median(contrast.values()),len(contrast),max(int(x['peak']) for x in values),
                   sum(int(x['over8']) for x in values),
                   sum(int(x['abs_sum']) for x in values)/(1920*1080*3*len(values))]


def derived(data):
    totals = []
    paired = []
    for suite,ids in GROUPS.items():
        stats,errors = games(data,suite)
        totals.extend(relative(stats,errors,suite))
        paired.extend(pairs(stats,suite,ids))
    return {'scores':table(STAT,totals),'paired':table(COMPARE,paired),'gpu':table(TIMES,[*timings(data),*timings(data,True)]),
            'scenes':table('series device clip start fold mode median_ms p95_ms cost_ms p95_cost_ms batches',per_scene(data)),
            'native':table('api device mode sse midpoint first roi1 second roi2 third roi3 median_ms p95_ms cost_ms blocks peak over8 mae',native(data)),
            'safety':table('mode sse core fringe moving background missing extra sse2 harm2 sse6 harm6',safety(data)),
            'sampling':table('scheme head seed gap samples sse gain better worse harm_pct',sampling(data)),
            'temporal':table('series game mode trajectory smoothness over3ref over3 reference_total stream_total '
                             'bend overhalf shared penalty contrast',
                             [*temporal(data),*temporal(data,True)])}


def dashboard(derived,template,gallery,cases):
    def convert(k):
        raw = csv.DictReader(io.StringIO(derived[k].decode()))
        return [{key:(value if key in ('game','suite','device','metric','scheme','series','api','clip') else float(value) if value else None)
                 for key,value in row.items()} for row in raw]
    items = {'scores':convert('scores'),'gpu':convert('gpu'),'temporal':convert('temporal'),'sampling':convert('sampling'),'limits':convert('safety'),
             'native':convert('native'),'scenes':convert('scenes'),'labels':LABELS,'gallery':gallery,'cases':cases}
    text = json.dumps(items,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    if template.count('/*RESULTS*/') != 1:
        raise ValueError('Bad template')
    return template.replace('/*RESULTS*/',text).encode()
