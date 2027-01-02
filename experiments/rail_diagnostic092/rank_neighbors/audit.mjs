import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [,,dir='.',single]=process.argv;
const sum=(a,k)=>a.reduce((s,r)=>s+r[k],0);
const delta=(a,k)=>100*(sum(a,k+'13')/sum(a,k+'9')-1);
const quant=(v,p)=>v.toSorted((a,b)=>a-b)[Math.ceil(p*v.length)-1].toFixed(5);
const groups=(a,k)=>Object.groupBy(a,r=>r[k]);
function report(label,a){
    const batches=a.filter(r=>r.j===1);
    const flow=batches.map(r=>r.flow13-r.flow9);
    const total=batches.map(r=>r.flow13+r.pack13-r.flow9-r.pack9);
    const frames=a.map(r=>(r.rgb13/r.rgb9-1)*100);
    const windows=Object.entries(groups(a,'window')).map(([w,s])=>[w,delta(s,'rgb')])
        .sort((x,y)=>y[1]-x[1]);
    const rem=a.filter(r=>r.window!==windows.at(-1)[0]);
    console.log(label,'RGB/gradient %',delta(a,'rgb').toFixed(5),delta(a,'grad').toFixed(5),
        'worse frames',frames.filter(x=>x>0).length+'/'+frames.length,
        'windows',windows.filter(([,x])=>x>0).length+'/'+windows.length,
        'worst window',windows[0][0],windows[0][1].toFixed(5),
        'worst frame',Math.max(...frames).toFixed(5),'without best',delta(rem,'rgb').toFixed(5),
        'flow ms delta P50/P95',quant(flow,.5),quant(flow,.95),
        'total ms delta P50/P95',quant(total,.5),quant(total,.95));
}
let shape;
for(const tier of single?[single]:[0,2]){
    const [head,...lines]=readFileSync(join(dir,'rank'+tier+'.csv'),'utf8').trim().split(/\r?\n/);
    const keys=head.split(',');
    const rows=lines.map(line=>{
        const cells=line.split(',');
        assert.equal(cells.length,keys.length);
        return Object.fromEntries(keys.map((key,i)=>{
            assert(cells[i] && (!i||Number.isFinite(+cells[i])));
            return [key,i?+cells[i]:cells[i]];
        }));
    });
    assert.equal(rows.length,648);
    const windows=groups(rows,'window');
    assert.equal(Object.keys(windows).length,72);
    for(const [i,window] of Object.values(windows).entries()){
        const mid=window[0].start+1;
        assert([3,6].includes(mid));
        assert.deepEqual(window.map(r=>r.n),[2,4,4,4,6,6,6,6,6]);
        for(const [n,batch] of Object.entries(groups(window,'n'))){
            batch.forEach((r,j)=>{
                assert.equal(r.j,j+1);
                assert.equal(r.first,i%2);
                assert.equal(r.start+Number(n)/2,mid);
                assert(r.changed>=0 && r.changed<=1920*1080);
                for(const k of ['rgb9','rgb13','grad9','grad13'])assert(Number.isSafeInteger(r[k])&&r[k]>=0);
                for(const k of ['flow9','flow13','pack9','pack13'])assert(r[k]===batch[0][k] && r[k]>0);
            });
        }
    }
    const ids=rows.map(r=>[r.window,r.n,r.j,r.start]);
    if(shape)assert.deepEqual(ids,shape);
    shape=ids;
    console.log('tier',tier);
    report('all',rows);
    for(const n of [2,4,6])report(n+'x',rows.filter(r=>r.n===n));
    for(const part of ['adapt','showcase','turn'])report(part,rows.filter(r=>r.window.startsWith(part+'-')));
}
console.log('OK');
