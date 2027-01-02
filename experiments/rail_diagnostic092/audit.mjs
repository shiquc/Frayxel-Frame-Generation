import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const [, , dir = '.', mode = 'all'] = process.argv;
assert(['all', 'smoke', 'synthetic'].includes(mode));
const sum = (xs, k) => xs.reduce((s, r) => s + r[k], 0);
const pct = (a, b) => b ? (100 * a / b).toFixed(5) : 'n/a';
function read(file) {
    const [head, ...lines] = readFileSync(join(dir, file), 'utf8').trim().split(/\r?\n/);
    const keys = head.split(',');
    return lines.map(line => {
        const values = line.split(',');
        assert.equal(values.length, keys.length);
        const row = {};
        for (const [i, k] of keys.entries()) {
            assert(values[i].length);
            if (['scene', 'version', 'region'].includes(k)) row[k] = values[i];
            else {
                row[k] = Number(values[i]);
                assert(Number.isFinite(row[k]), k);
            }
        }
        assert([2, 4, 6].includes(row.n) && row.j > 0 && row.j < row.n);
        return row;
    });
}
const key = r => [r.scene, r.n, r.start, r.j, r.style, r.speed].join('/');
const factorial = ['base', 'noEdge', 'noLine', 'noEdgeLine', 'noRank', 'noEdgeRank', 'noLineRank', 'none'];
function checkImages(rows, synth, count, phase = 'all') {
    const versions = phase === 'search' ? ['base','horizontal','supported',synth?'nearest10':'patch10'] :
        phase === 'trial' ? ['base','endpoints','guarded'] :
        [...factorial, ...(synth ? ['nearest', 'exactRank', 'exactFine'] : ['patch'])];
    assert.equal(rows.length, versions.length * count);
    const base = rows.filter(r => r.version === 'base');
    assert.equal(new Set(base.map(key)).size, count);
    assert(base.every(r => r.area > 0 && r.changed === 0 && r.roiChanged === 0));
    for (const v of versions) {
        const vs = rows.filter(r => r.version === v);
        assert.equal(vs.length, count);
        vs.forEach((r, i) => {
            const b = base[i];
            assert.equal(key(r), key(b));
            assert.equal(r.area, b.area);
            assert.equal(r.rimArea, b.rimArea);
            assert(r.rim <= r.roi && r.rim <= r.edge80 && r.edge16 <= r.edge80 && r.edge80 <= r.full);
            assert(r.roiChanged <= r.changed && r.roiChanged <= r.area);
            assert(r.edgeGainBound <= b.rim && r.edgeGainBound >= b.rim - r.rim);
        });
    }
}
function report(rows, group, brief) {
    const base = rows.filter(r => r.version === 'base');
    console.log(group, base.length, 'rim samples', base.filter(r => r.rimArea).length,
                'metrics (%): roi rim edge16 edge80 full gradient post fixed | roi better/same/worse | changed frames | rim possible gain (%)');
    for (const v of new Set(rows.map(r => r.version))) {
        if (v === 'base' || (brief && factorial.indexOf(v) > 0 && !['noRank','noLine','noEdge'].includes(v))) continue;
        const vs = rows.filter(r => r.version === v);
        const fields = ['roi','rim','edge16','edge80','full','gradient','post','fixed'];
        const distribution = [-1, 0, 1].map(s => vs.filter((r, i) => Math.sign(r.roi - base[i].roi) === s).length);
        console.log(v, ...fields.map(k => pct(sum(vs,k) - sum(base,k), sum(base,k))),
                    distribution.join('/'), vs.filter(r => r.changed).length, pct(sum(vs,'edgeGainBound'),sum(base,'rim')));
        if (!brief && ['noEdge','noRank','patch','endpoints','guarded','horizontal','supported'].includes(v)) {
            for (const k of ['roi','rim']) {
                const ds = vs.map((r,i) => ({id:key(r),d:(r[k]-base[i][k])/base[i][k]}))
                    .filter(r => Number.isFinite(r.d)).sort((a,b) => a.d-b.d);
                console.log(k,'better/same/worse',[-1,0,1].map(s => ds.filter(r => Math.sign(r.d)===s).length).join('/'),
                            'worst %',pct(ds.at(-1).d,1),ds.at(-1).id);
            }
        }
    }
}
function motion(rows, synth, group) {
    const n = sum(rows,'total');
    if (synth) {
        const fields = ['chosen','checked','available','missed','rejected','restored'];
        console.log(group,n,'selected/checked/available/missed/rejected/restored %',
                    ...fields.map(k => pct(sum(rows,k),n)));
    } else {
        console.log(group,n,'patch swaps %',pct(sum(rows,'swaps'),n),
                    'proxy change %',pct(sum(rows,'best')-sum(rows,'raw'),sum(rows,'raw')));
    }
}
const groupShapes = [];
for (const tier of [0,2]) {
    const images = read('images-' + mode + tier + '.csv');
    const flows = read('motion-' + mode + tier + '.csv');
    const trial = mode === 'all' ? read('images-trial' + tier + '.csv') : [];
    const search = mode === 'all' ? read('images-search' + tier + '.csv') : [];
    const ten = mode === 'all' ? read('motion-search' + tier + '.csv') : [];
    if(mode === 'all') {
        for(const replay of [trial,search])
            assert.deepEqual(replay.filter(r => r.version === 'base'),images.filter(r => r.version === 'base'));
        const prior=flows.filter(r => r.region.startsWith('rank'));
        assert.equal(ten.length, prior.length);
        for(const [i, r] of ten.entries()){
            const a=prior[i];
            assert.equal(key(r),key(a));
            for(const field of ['region','total','chosen','checked','raw','rejected','restored'])assert.equal(r[field],a[field]);
            assert(r.available>=a.available && r.available<=r.total && r.best<=a.best+1e-5);
            assert.equal(r.available,r.chosen+r.missed);
        }
    }
    console.log('Tier', tier);
    for (const synth of [false,true]) {
        const cases = images.filter(r => (r.style >= 0) === synth);
        const vectors = flows.filter(r => (r.style >= 0) === synth);
        const count = synth ? (mode === 'all' ? 432 : mode === 'smoke' ? 9 : 144) : mode === 'all' ? 117 : 0;
        checkImages(cases,synth,count);
        const main = cases.filter(r => r.version === 'base' && (!synth || r.j === 1));
        const regions = synth ? ['rankInner','rankRim','fineInner','fineRim'] : ['rankInner','rankRim'];
        assert.equal(vectors.length,main.length * regions.length);
        for (const region of regions) {
            const group = vectors.filter(r => r.region === region);
            assert.deepEqual(group.map(key), main.map(key));
        }
        for (const r of vectors) {
            assert.equal(r.available,r.chosen + r.missed);
            assert.equal(r.checked,r.chosen - r.rejected + r.restored);
            assert(r.available <= r.total && r.swaps <= r.total && r.best <= r.raw + 1e-5);
        }
        if (!count) continue;
        const label = synth ? 'layers' : 'real';
        assert.equal(new Set(main.map(r => r.scene)).size, synth ? (mode==='all'?3:1) : 13);
        report(cases,label,false);
        for (const n of [2,4,6]) report(cases.filter(r => r.n === n),label+' '+n+'x',true);
        if(mode === 'all'){
            const test = trial.filter(r => (r.style >= 0) === synth);
            checkImages(test,synth,count,'trial');
            report(test,label+' trial',false);
            for(const n of [2,4,6]) report(test.filter(r => r.n === n),label+' trial '+n+'x',true);
            const added = search.filter(r => (r.style >= 0) === synth);
            checkImages(added,synth,count,'search');
            report(added,label+' search',false);
            for(const n of [2,4,6]) report(added.filter(r => r.n === n),label+' search '+n+'x',true);
            const wider=ten.filter(r => (r.style >= 0)===synth && r.region==='rankRim');
            motion(wider,synth,'tenRim');
            for(const n of [2,4,6]){
                motion(vectors.filter(r=>r.region==='rankRim' && r.n===n),synth,'nineRim '+n+'x');
                motion(wider.filter(r=>r.n===n),synth,'tenRim '+n+'x');
            }
        }
        for (const region of regions) motion(vectors.filter(r => r.region === region),synth,region);
        const rank = vectors.filter(r => r.region.startsWith('rank'));
        motion(rank,synth,'overall rank');
        for (const n of [2,4,6]) motion(rank.filter(r => r.n===n),synth,'rank '+n+'x');
        if (synth) {
            for(const speed of [.85,-1.85,3.45,-7.35]){
                const vs = rank.filter(r => r.speed===speed);
                if (vs.length) {
                    motion(vs,true,'speed '+speed);
                    const subset=cases.filter(r => r.speed===speed);
                    const error=v=>sum(subset.filter(r => r.version===v),'roi');
                    console.log('speed',speed,'nearest / exactRank ROI %',
                        ...['nearest','exactRank'].map(v=>pct(error(v)-error('base'),error('base'))));
                }
            }
        }
    }
    groupShapes.push(images.map(r => [key(r),r.version,r.area,r.rimArea]));
}
assert.deepEqual(...groupShapes);
console.log('OK');
