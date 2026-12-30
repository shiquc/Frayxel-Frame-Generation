"""Rebuild all student summary tables offline using only the recorded measurements."""
import csv
import json
import statistics as st
from collections import defaultdict
from spec import SERIES,NATIVE,SETS,NAMES,parse,d
import report as prior
from report import table,pct,quantile


def prefix(key):
    return '' if key=='main' else key+'/'


def gpu(data,ids):
    blocks = defaultdict(lambda:defaultdict(dict))
    for x in data['timing']:
        tag = (x['clip'],int(x['start']),int(x['rep']))
        blocks[x['device']][tag][int(x['mode'])] = float(x['total'])
    for device,groups in blocks.items():
        for m in ids:
            by_clip = defaultdict(list)
            for (c,b,_),pair in groups.items():
                by_clip[c,b].append(pair)
            for (c,b),items in list(by_clip.items())+[(('all',0),list(groups.values()))]:
                times = [a[m] for a in items]
                changes = [a[m]-a[0] for a in items]
                yield [device,m,c,b,len(items),st.median(times),quantile(times,.95),
                       st.median(changes),quantile(changes,.95),st.median(a[m]-a[1149] for a in items)]


def synth(data,ids):
    rows = data['limit_synth']
    for m in ids:
        values = [m]
        for k in ('sse','core','fringe','moving','background','missing','extra'):
            total = lambda i:sum(int(r[k]) for r in rows if int(r['mode'])==i)
            values.append(pct(total(m),total(0)))
        yield values


def local(data):
    total = defaultdict(lambda:defaultdict(float))
    for fold in range(1,10):
        for r in data[f'local/{fold}']:
            x = total[int(r['gap']),int(r['mode'])]
            for k in ('candidates','active','changed','before','after','teacher','harm'):
                x[k] += float(r[k])
            x['peak'] = max(x['peak'],float(r['peak']))
    for (gap,m),x in total.items():
        yield [gap,m,int(x['candidates']),int(x['active']),int(x['changed']),pct(x['after'],x['before']),
               pct(x['teacher'],x['before']),100*x['harm']/x['before'],x['peak']]


def paired(data,ids,name):
    groups = prior.games(data,name)[0]
    for m in ids:
        if m<30000:
            continue
        peers = [0,1149,20014]
        if m in (30001,30003,30005,30007,31001,31003,31005,31007,31009,31011,31013):
            peers.append(m-1)
        if m in (30002,30003,30006,30007,31002,31003,31006,31007):
            peers.append(m-2)
        if 31008<=m<=31011:
            peers.append(m-4)
        if 31004<=m<=31007:
            peers.append(m-4)
        if m in (31002,31003):
            peers.append(m-996)
        if m in (31012,31013):
            peers.extend((1000,m-2))
        if m in (32005,32007,32009,32011,32013):
            peers.append(m-1000)
        if m in (32008,32010,32012):
            peers.append(m-1000)
        if m==32014:
            peers.append(32011)
        for b in dict.fromkeys(peers):
            if b not in ids:
                continue
            for field in ('sse','distortion','missing','stable_sse','moving_sse','high_sse'):
                a0,b0 = [groups['all'][key][field] for key in (m,b)]
                pairs = [(v[m][field],v[b][field]) for k,v in groups.items() if k!='all' and v[b][field]]
                ratios = [pct(a,z) for a,z in pairs]
                drops = [pct(a0-a,b0-z) for a,z in pairs if z<b0]
                if not ratios or not drops:
                    continue
                yield [name,m,b,field,len(ratios),pct(a0,b0),st.median(ratios),sum(t<0 for t in ratios),
                       sum(t>0 for t in ratios),min(ratios),max(ratios),min(drops),max(drops)]


def failures(data,ids):
    lookup = {(int(x['case']),int(x['mode'])):x for x in data['failures']}
    for i in range(3):
        ref = lookup[i,0]
        for m in ids:
            x = lookup[i,m]
            yield [i,m,pct(int(x['full']),int(ref['full'])),pct(int(x['roi']),int(ref['roi'])),
                   (int(x['roi'])/(384*216*3))**.5,int(x['changed']),int(x['peak'])]


def subset(rows,tag):
    pre = prefix(tag)
    return {k[len(pre):]:v for k,v in rows.items() if k.startswith(pre) and not (tag=='main' and k.startswith(('extra/','repeat/')))}


# Reproduce an arbitrary side-by-side comparison without subtracting published medians.
CROSS = ('suite mode peer sse distortion border missing extra stable_sse high_sse moving_sse abs_error '
         'frames improved worse_half worst games wins losses drop_min drop_max paired_ms p95_delta slowest_ms')


def increments(data,ids):
    samples = defaultdict(lambda:defaultdict(dict))
    for x in data['timing']:
        card = 'AMD' if x['device'].startswith('AMD') else 'NVIDIA'
        key = x['clip'],x['start'],x['rep']
        samples[card][key][int(x['mode'])] = float(x['total'])
    cost = {}
    for card,blocks in samples.items():
        for m in ids:
            for peer in ids:
                scenes = defaultdict(list)
                for (clip,start,_),batch in blocks.items():
                    scenes[clip,start].append(batch[m]-batch[peer])
                values = [v for scene in scenes.values() for v in scene]
                cost[card,m,peer] = (st.median(values),quantile(values,.95),max(map(st.median,scenes.values())))
    for name in SETS:
        groups,_ = prior.games(data,name)
        frames = defaultdict(dict)
        for x in data[name+'/photo']:
            key = tuple(x[k] for k in ('clip','start','n','k'))
            frames[int(x['mode'])][key] = int(x['sse'])
        games = [g for g in groups if g!='all']
        card = 'AMD' if name=='radeon' else 'NVIDIA'
        for m in ids:
            a = groups['all'][m]
            for peer in ids:
                b = groups['all'][peer]
                fields = 'sse distortion border missing extra stable_sse high_sse moving_sse abs_error'.split()
                errors = [pct(a[k],b[k]) for k in fields]
                pairs = [(value,frames[peer][k]) for k,value in frames[m].items()]
                worst = max((pct(u,v) for u,v in pairs if v),default=None)
                sums = [(groups[g][m]['sse'],groups[g][peer]['sse']) for g in games]
                drop = [pct(a['sse']-u,b['sse']-v) for u,v in sums if v<b['sse']]
                yield [name,m,peer,*errors,len(pairs),sum(u<v for u,v in pairs),
                       sum(200*u>201*v for u,v in pairs),worst,len(games),
                       sum(u<v for u,v in sums),sum(u>v for u,v in sums),
                       min(drop),max(drop),*cost[card,m,peer]]


def derived(data):
    names = {
        'scores':prior.STAT,'paired':prior.COMPARE,'increment':CROSS,
        'gpu':'device mode clip start batches median p95 cost p95_delta vs_fixed',
        'synthetic':'mode sse core fringe moving background missing extra',
        'positions':'gap mode candidates active changed sse teacher harm peak',
        'failures_summary':'case mode full roi rmse changed peak',
        'temporal':'game mode trajectory smoothness over3ref over3 reference_total stream_total bend overhalf shared penalty contrast'}
    records = {key:[] for key in names}
    original = prior.FOLLOW,prior.NATIVE
    try:
        for tag,ids in SERIES.items():
            cur = subset(data,tag)
            prior.FOLLOW = ids
            for name in SETS:
                stats,errors = prior.games(cur,name)
                records['scores'].extend([[tag,*x] for x in prior.relative(stats,errors,name)])
                records['paired'].extend([[tag,*x] for x in paired(cur,ids,name)])
            records['increment'].extend([[tag,*x] for x in increments(cur,ids)])
            records['gpu'].extend([[tag,*x] for x in gpu(cur,ids)])
            records['synthetic'].extend([[tag,*x] for x in synth(cur,ids)])
            records['positions'].extend([[tag,*x] for x in local(cur)])
            records['failures_summary'].extend([[tag,*x] for x in failures(cur,ids)])
            records['temporal'].extend([[tag,*x[1:]] for x in prior.temporal(cur,True)])
        totals = {k:table('series '+header,records[k]) for k,header in names.items()}
        prior.NATIVE = NATIVE
        totals['native'] = table('api device mode sse midpoint first roi1 second roi2 third roi3 median_ms p95_ms cost_ms blocks peak over8 mae',
                                 prior.native(data))
    finally:
        prior.FOLLOW,prior.NATIVE = original
    return totals


def dashboard(tables,template,cases,example):
    def rows(label):
        keep = ('series','game','suite','clip','metric','device','api')
        return [{k:(v if k in keep else float(v) if v else None) for k,v in x.items()} for x in parse(tables[label])]
    bundle = {k:rows(k) for k in tables if k!='paired'}
    bundle.update(names=NAMES,cases=cases,example=example)
    text = json.dumps(bundle,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    assert template.count('/*RESULTS*/')==1
    return template.replace('/*RESULTS*/',text).encode('utf8')
