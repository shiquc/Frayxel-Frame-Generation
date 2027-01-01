// Run from the directory containing the unpacked CSV files.
import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
function read(name) {
    const [header,...lines]=readFileSync(name+'.csv','utf8').trim().split(/\r?\n/);
    const fields=header.split(',');
    return lines.map(line=>{
        const values=line.split(',');
        assert.equal(values.length,fields.length);
        return Object.fromEntries(values.map((x,i)=>[fields[i],isNaN(+x)?x:+x]));
    });
}
const key=r=>[r.scene,r.n,r.start].join('/');
const groups={'final-dev':250,'final-hold':375,'final-nine':2250,'final-general':648,synth:81,stress:162};
const hit=r=>Math.max(r.global,r.band)>.006;
const sum=(rows,k)=>rows.reduce((a,r)=>a+r[k],0);
for(const tier of [0,2]) {
    const batches=new Set();
    const validation=[];
    for(const [prefix,count] of Object.entries(groups)) {
        const rows=read(prefix+tier);
        assert.equal(rows.length,2*count,prefix);
        const map=new Map();
        for(const r of rows) {
            assert([2,4,6].includes(r.n) && r.j>0 && r.j<r.n);
            const id=key(r)+'/'+r.j;
            if(r.version==='base') {
                assert(!map.has(id));
                map.set(id,r);
                assert.equal(r.changed,0);
                continue;
            }
            assert.equal(r.version,'candidate');
            const b=map.get(id);
            assert(b && b.pixels===r.pixels);
            map.delete(id);
            for(const k of ['full','box','strip','edge16','edge80','gradient','temporal','edgeTime','fixed']) {
                assert(Number.isSafeInteger(r[k]) && r[k]>=0);
                // The previous output may still differ for a temporal pair.
                if(!r.changed && k!=='temporal' && k!=='edgeTime') assert.equal(r[k],b[k]);
            }
            if(prefix.startsWith('final-') && prefix!=='final-general') batches.add(key(r));
            if(prefix==='final-hold' || prefix==='final-nine') validation.push(b,r);
            if(r.scene.startsWith('still')) assert.equal(r.full,0);
        }
        assert.equal(map.size,0);
    }
    const probe=read('probe'+tier),positive=read('positive'+tier);
    assert.equal(probe.length,1265);
    assert.deepEqual(new Set(probe.map(key)),batches);
    assert(!probe.some(hit));
    assert.equal(positive.length,99);
    assert(positive.some(r=>r.scene==='upright' && hit(r)));
    const times=read('time'+tier);
    assert.equal(times.length,300);
    for(const n of [2,4,6]) {
        assert.equal(new Set(times.filter(r=>r.n===n).map(r=>r.i)).size,100);
        const part=validation.filter(r=>r.n===n && r.pixels);
        const mae=version=>{
            const a=part.filter(r=>r.version===version);
            assert.equal(a.length,36);
            return sum(a,'strip')/(3*sum(a,'pixels'));
        };
        console.log('tier',tier,n+'x','strip MAE',mae('base').toFixed(5),'->',mae('candidate').toFixed(5));
    }
}
const copy=read('devbase');
assert.equal(copy.length,500);
assert(copy.every(r=>r.changed===0));
console.log('Verified counts, pairs, probe coverage, timing indices and unchanged frames.');
