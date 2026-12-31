"""Offline summaries for fixed-weight transfer, within-card and within-cohort."""
from collections import defaultdict
import csv
import json
import math
import statistics as st

import protocol as p
import report as prior
from report import pct,table,quantile
from protocol import parse


def index(data,name):
    roll = defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
    errors = defaultdict(lambda:defaultdict(dict))
    owners = p.membership(name)
    for layer in ('photo','edges','tracks'):
        for row in data[name+'/'+layer]:
            c,b,n = (row[k] for k in ('clip','start','n'))
            m = int(row['mode'])
            # Each key other than identifiers is accumulated exactly once per source table.
            vals = {k:float(v) for k,v in row.items() if k not in ('clip','start','n','k','mode')}
            if layer=='tracks':
                vals['supported'] = int(int(row['neighbours'])>0)
                vals['sequences'] = 1
            for g in p.tags(name,c,b,n,owners):
                r = roll[g][m]
                for k,v in vals.items():
                    r[k]+=v
                if layer=='photo':
                    errors[g][m][c,b,n,row['k']] = int(row['sse'])
    return roll,errors


MEASURES = ('sse','border','missing','extra','high_sse','stable_sse','moving_sse',
            'abs_error','distortion','acceleration')
SCORES = ('suite group label mode frames '+' '.join(MEASURES)+
          ' improved worse_half perfect worst clip start n k total_sse high_pixels true_edges miss_count miss_rate '
          'miss_pp newly_lost recovered supported sequences neighbours')
BANDS = 'suite band mode truth missing extra miss_rate miss_pp lost recovered'
PAIRS = ('suite mode peer metric pooled games wins ties losses median low high drop_min drop_max cost delta95')


def quality(data,name,ids):
    roll,errors = index(data,name)
    for (group,label),items in roll.items():
        base = items[0]
        src = errors[group,label]
        for m in ids:
            cur = items[m]
            pairs = [(a,src[0][j],j) for j,a in src[m].items()]
            worst,key = max(((pct(a,b),j) for a,b,j in pairs if b),default=(None,['']*4))
            rate = lambda q:100*q['missing']/q['true_edges'] if q['true_edges'] else None
            yield [name,group,label,m,len(pairs),*[pct(cur[f],base[f]) for f in MEASURES],
                   sum(a<b for a,b,_ in pairs),sum(b>0 and 200*a>201*b for a,b,_ in pairs),
                   sum(b==0 and a>0 for a,b,_ in pairs),worst,*key,int(cur['sse']),int(cur['high']),
                   int(cur['true_edges']),int(cur['missing']),rate(cur),rate(cur)-rate(base) if cur['true_edges'] else None,
                   int(cur['lost0']+cur['lost1']),int(cur['found0']+cur['found1']),
                   int(cur['supported']),int(cur['sequences']),int(cur['neighbours'])]


def compare(data,name,ids):
    roll,_ = index(data,name)
    all_games = roll['all','all']
    group = [v for (tag,_),v in roll.items() if tag=='game']
    batches = defaultdict(dict)
    for a in data['timing']:
        if a['device'].startswith('AMD' if name=='integrated' else 'NVIDIA'):
            batches[a['clip'],a['start'],a['rep']][int(a['mode'])] = float(a['total'])
    for m in ids:
        for peer in ids:
            times = [a[m]-a[peer] for a in batches.values()]
            cost,upper = st.median(times),quantile(times,.95)
            for metric in ('sse','high_sse','distortion','missing','extra','stable_sse','moving_sse','abs_error'):
                a,b = all_games[m][metric],all_games[peer][metric]
                values = [(r[m][metric],r[peer][metric]) for r in group]
                rel = [pct(c,d) for c,d in values if d]
                subs = [pct(a-c,b-d) for c,d in values if d<b]
                if not rel or not subs:
                    continue
                yield [name,m,peer,metric,pct(a,b),len(rel),sum(t<0 for t in rel),sum(t==0 for t in rel),
                       sum(t>0 for t in rel),st.median(rel),min(rel),max(rel),min(subs),max(subs),cost,upper]


def frame_comparisons(data,name,ids):
    # Check all failures against the chosen peer, even if both beat the stock renderer.
    _,errors = index(data,name)
    src = errors['all','all']
    owners = p.membership(name)
    for m in ids:
        for peer in ids:
            pairs = [(a,src[peer][key],key) for key,a in src[m].items()]
            ratios = [(pct(a,b),key) for a,b,key in pairs if b]
            worst,key = max(ratios,default=(None,('','','','')))
            game = owners[key[:3]][0] if worst is not None else ''
            yield [name,m,peer,len(pairs),sum(a<b for a,b,k in pairs),sum(a==b for a,b,k in pairs),
                   sum(a>b for a,b,k in pairs),sum(b>0 and 200*a>201*b for a,b,k in pairs),
                   sum(b==0 and a>0 for a,b,k in pairs),worst,game,*key,src[m].get(key),src[peer].get(key)]


def bands(data,name,ids):
    roll = index(data,name)[0]['all','all']
    for band in range(4):
        for m in ids:
            total,miss,extra,lost,found = [int(roll[m][f'{k}{band}']) for k in ('truth','missing','extra','lost','found')]
            yield [name,band,m,total,miss,extra,100*miss/total if total else None,
                   100*(lost-found)/total if total else None,lost,found]


def timing(data):
    rows = defaultdict(lambda:defaultdict(dict))
    for r in data['timing']:
        key = r['clip'],r['start'],r['rep']
        rows[r['device']][key][int(r['mode'])] = float(r['total'])
    for device,groups in rows.items():
        for m in p.FULL:
            scenes = defaultdict(list)
            for (clip,start,_),q in groups.items():
                scenes[clip,start].append(q)
            for (clip,start),items in [*scenes.items(),(('all','0'),list(groups.values()))]:
                actual = [q[m] for q in items]
                delta = [q[m]-q[0] for q in items]
                yield [device,m,clip,start,len(items),st.median(actual),quantile(actual,.95),
                       st.median(delta),quantile(delta,.95),st.median(q[m]-q[1000] for q in items),
                       st.median(q[m]-q[31012] for q in items)]


def native_rows(data):
    # Interleaved D3D11 rounds and native four-launch blocks have different sampling units.
    values = defaultdict(list)
    def collect(stage,records):
        raw = defaultdict(dict)
        for a in records:
            m = int(a['mode'])
            if stage=='first' and (a['card']!='0' or a['api']!='d3d12' or m not in p.CONFIRM):
                continue
            series = stage,a['api'],int(a['card']),a['device'],m,a['clip'],int(a['start'])
            key = series+(int(a['rep'])//4,)
            raw[key][int(a['rep'])%4] = float(a['total'])
        for k,v in raw.items():
            values[k[:-1]].append(((v[0]+v[3])/2,(v[1]+v[2])/2))
    collect('first',p.previous('native_time'))
    collect('again',data['confirmation'])
    collect('fixed',data['port_time'])
    groups = defaultdict(dict)
    for a in data['loop/timing']:
        key = a['device'],a['clip'],int(a['start']),int(a['rep'])
        groups[key][int(a['mode'])] = float(a['total'])
    for (dev,clip,start,_),row in groups.items():
        for m,t in row.items():
            values['fixed','d3d11',int(dev.startswith('NVIDIA')),dev,m,clip,start].append((t,row[0]))
    overall = defaultdict(list)
    for key,items in values.items():
        overall[key[:5]+('all',0)].extend(items)
    for key,items in sorted({**values,**overall}.items()):
        delta = [a-b for a,b in items]
        yield [*key,len(items),st.median(a for a,b in items),st.median(b for a,b in items),
               st.median(delta),quantile(delta,.95)]


def pixel_rows(data):
    groups = defaultdict(list)
    for a in data['port_pixels']:
        key = a['api'],int(a['card']),a['device'],int(a['mode']),int(a['peer'])
        groups[key].append(a)
    bins = {(int(a['mode']),a['format']):int(a['bytes']) for a in data['compiled'] if a['shader'].endswith('_paired')}
    for key,items in sorted(groups.items()):
        api,h,dev,m,peer = key
        fmt = {'d3d12':'dxil','vk':'spv'}.get(api)
        count = sum(641*357 if a['clip']=='odd' else 1920*1080 for a in items)
        yield [*key,len(items),count,sum(int(a['changed'])>0 for a in items),max(int(a['peak']) for a in items),
               *[sum(int(a[k]) for a in items) for k in ('abs_sum','changed','over1','over8')],
               *(bins.get((p.KEY[j]%1000,fmt)) for j in (peer,m))]


def derived(data):
    tables = {}
    for method,header,key in ((quality,SCORES,'scores'),(bands,BANDS,'bands'),(compare,PAIRS,'compare')):
        tables[key] = table(header,(r for name,ids in p.SUITES.items() for r in method(data,name,ids)))
    tables['gpu'] = table('device mode clip start count median p95 cost delta95 vs_grid vs_linear',timing(data))
    tables['frames'] = table('suite mode peer frames better equal worse worse_half perfect worst game clip start n k '
                             'sse reference',(a for name,ids in p.SUITES.items() for a in frame_comparisons(data,name,ids)))
    tables['native'] = table('stage api card device mode clip start count median baseline cost delta95',native_rows(data))
    tables['pixels'] = table('api card device mode peer frames pixels affected peak abs_sum changed over1 over8 '
                             'direct_bytes loop_bytes',pixel_rows(data))
    old = prior.FOLLOW
    try:
        prior.FOLLOW = p.REPLAY
        tables['motion'] = table('game mode trajectory smoothness over3ref over3 reference_total stream_total '
                                 'bend overhalf shared penalty contrast',(r[1:] for r in prior.temporal(data,True)))
    finally:
        prior.FOLLOW = old
    return tables


def dashboard(tables,template,gallery):
    text = {'suite','group','label','game','clip','device','metric','api','stage'}
    def convert(row):
        return {k:v if k in text else (float(v) if v else None) for k,v in row.items()}
    bundle = {k:[convert(r) for r in parse(v)] for k,v in tables.items()}
    bundle.update(names=p.METHODS,suites=p.SUITE_NAMES,examples=gallery)
    values = json.dumps(bundle,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    assert template.count('/*DATA*/')==1
    return template.replace('/*DATA*/',values).encode('utf8')
