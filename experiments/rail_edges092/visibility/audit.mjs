// Run with cwd set to the unpacked archive. No GPU or game files needed.
import assert from 'node:assert/strict';
import {read,summary} from './scores.mjs';
const sum=(r,k)=>r.reduce((s,a)=>s+a[k],0);
const versions=(xs,v)=>xs.filter(a=>a.version===v);
const key=a=>[a.background,a.style,a.velocity,a.scene,a.start,a.n,a.j].join('/');
const quant=(arr,q)=>arr.slice().sort((a,b)=>a-b)[Math.ceil(arr.length*q)-1].toFixed(5);
function timings(group,tier,labels,activeLabels){
    for(const category of ['time','active']){
        const xs=read(group+'-'+category+tier+'.csv');
        const variants=category==='time'?labels:activeLabels;
        const multipliers=category==='time'?[2,4,6]:[6];
        assert.equal(xs.length,variants.length*multipliers.length*100);
        for(const v of variants)for(const n of multipliers){
            const pairs=xs.filter(a=>a.n===n && a.version===v);
            assert.equal(pairs.length,100);
            assert(pairs.every((a,i)=>a.i===i&&a.flow0>0&&a.flow1>0&&a.fusion0>0&&a.fusion1>0));
            const a=pairs.map(s=>s.flow0+s.fusion0),b=pairs.map(s=>s.flow1+s.fusion1),d=b.map((x,i)=>x-a[i]);
            console.log('ms',category,tier,v,n,...[a,b,d].map(x=>[quant(x,.5),quant(x,.95)].join('/')));
        }
    }
}
function verify(xs,labels,n){
    const base=versions(xs,'base');
    assert.equal(xs.length,labels.length*n);
    assert.equal(new Set(base.map(key)).size,n);
    for(const v of labels){
        const list=versions(xs,v);
        assert.equal(list.length,n);
        list.forEach((a,i)=>{
            assert.equal(key(a),key(base[i]));
            for(const k of ['area','rimArea','pixels'])assert.equal(a[k],base[i][k]);
            for(const [k,val] of Object.entries(a))if(!['scene','version','background'].includes(k))assert(Number.isFinite(val));
        });
    }
}
for(const card of [0,1]){
    const all=read('final-api'+card+'.csv');
    assert.equal(all.length,60);
    for(const v of ['official','control','round','combined']){
        const xs=all.filter(a=>a.variant===v);
        assert.equal(new Set(xs.map(a=>a.api+'/'+a.phase)).size,15);
        const peak=Math.max(...xs.map(a=>Math.max(a.maxAligned,a.maxVsPair12)));
        console.log('GPU',card,v,'max',peak,'>8 vs D3D11',sum(xs,'largeAligned'));
        assert(xs.every(a=>a.adapter===card));
        if(v==='control')assert.equal(sum(xs,'changedVsSameApi'),0);
        if(v==='round'||v==='combined'){
            assert.equal(sum(xs,'largeAligned'),0);
            assert(peak<=3);
            assert(xs.filter(a=>a.phase===4).every(a=>a.r<=126 && a.trueR===78));
        }
        if(v==='combined'){
            for(const a of xs.filter(a=>a.phase===1)){
                const ref=all.find(b=>b.api===a.api&&b.phase===1&&b.variant==='official');
                console.log(a.api,'6x first rail', (100*(a.rails1/ref.rails1-1)).toFixed(5));
            }
        }
    }
    assert.equal(read('trace'+card+'.csv').length,36);
}
for(const tier of [0,2]){
    const combined=[];
    for(const [mode,n] of Object.entries({masked:432,reserve:432,fresh:576,shift:432,focus:60,spot:117,stress:162})){
        const file='final-'+mode+tier+'.csv',xs=read(file);
        const labels=['base','light','guardOnly','combined'];
        if(['spot','focus'].includes(mode))labels.push('limited');
        verify(xs,labels,n);
        if(mode==='spot'){
            assert.equal(new Set(xs.map(a=>a.scene)).size,13);
            assert(xs.every(a=>a.pixels>0));
            summary(file,xs,['strip','edge16','edge80','full']);
            const a=versions(xs,'light'),b=versions(xs,'combined');
            console.log('Strip changes vs light',b.filter((r,i)=>r.strip<a[i].strip).length,'better',b.filter((r,i)=>r.strip>a[i].strip).length,'worse');
            for(const n of [2,4,6])summary(file+'/'+n,xs.filter(a=>a.n===n),['strip','edge16','edge80','full']);
        }else if(mode==='stress')summary(file,xs,['edge16','edge80','full']);
        else if(mode!=='focus'){
            combined.push(...xs.map(a=>({...a,background:mode+'-'+a.background})));
            summary(file,xs,['rails','border','post','fixed','full']);
        }else{
            console.log(file,'first phase',xs.filter(a=>a.velocity===-1.85&&a.j===1).map(a=>[a.background,a.version,a.rails].join('/')).join(' '));
        }
    }
    summary('all overlays '+tier,combined,['rails','border','post','fixed','full']);
    timings('final',tier,['guardOnly','combined'],['light','guardOnly','combined']);
}
const picks=read('pictures.csv');
assert.equal(picks.length,6);
const ref=read('final-focus0.csv');
for(const p of picks.slice(1,3))for(const [v,k] of [['base','base'],['light','shield'],['combined','light']]){
    const a=ref.find(a=>a.background===p.scene&&a.velocity===p.speed&&a.version===v&&a.j===p.j);
    if(v!=='combined')assert.equal(p[k],a.rails);
    else {
        const r=read('cost-focus0.csv').find(r=>r.background===p.scene && r.velocity===p.speed && r.j===p.j && r.version==='economy');
        assert.equal(p[k],r.rails);
    }
}
for(const card of [0,1]){
    const all=read('cost-api'+card+'.csv');
    assert.equal(all.length,45);
    for(const v of ['tolerant','economy']){
        const xs=all.filter(a=>a.variant===v);
        assert.equal(new Set(xs.map(a=>a.api+'/'+a.phase)).size,15);
        const peak=Math.max(...xs.map(a=>Math.max(a.maxAligned,a.maxVsPair12)));
        console.log('GPU',card,v,'max',peak,'>8 vs D3D11',sum(xs,'largeAligned'));
        if(v==='tolerant'||v==='economy'){
            assert(peak<=(card===1?3:1));
            assert.equal(sum(xs,'largeAligned'),0);
            const first=xs.filter(a=>a.phase===1);
            for(const a of first)assert(a.rails1<all.find(b=>b.variant==='official'&&b.api===a.api&&b.phase===1).rails1 || v==='tolerant');
        }
    }
}
for(const tier of [0,2]){
    for(const category of ['focus','spot']){
        const file='cost-'+category+tier+'.csv',xs=read(file);
        verify(xs,['base','epsilon','economy'],category==='focus'?60:117);
        summary(file,xs,category==='focus'?['rails','border','fixed','full']:['strip','edge16','edge80','full']);
    }
    timings('cost',tier,['epsilon','economy'],['epsilon','economy']);
    const overlay=[];
    for(const [mode,n] of Object.entries({masked:432,reserve:432,fresh:576,shift:432,stress:162})){
        const file='cost-'+mode+tier+'.csv',xs=read(file);
        verify(xs,['base','epsilon','economy'],n);
        const prior=versions(read('final-'+mode+tier+'.csv'),'base');
        assert.deepEqual(versions(xs,'base'),prior);
        if(mode==='stress')summary(file,xs,['edge16','edge80','full']);
        else {
            overlay.push(...xs.map(a=>({...a,background:mode+'-'+a.background})));
            summary(file,xs,['rails','border','post','fixed','full']);
        }
    }
    summary('cost overlays '+tier,overlay,['rails','border','post','fixed','full']);
    const past=read('final-spot'+tier+'.csv'),curr=read('cost-spot'+tier+'.csv');
    assert.deepEqual(versions(curr,'base'),versions(past,'base'));
    const a=versions(past,'light'),b=versions(curr,'economy');
    console.log('Compared with third, better / worse',tier,b.filter((r,i)=>r.strip<a[i].strip).length,b.filter((r,i)=>r.strip>a[i].strip).length);
    for(const n of [2,4,6])summary('economy/'+tier+'/'+n,curr.filter(a=>a.n===n),['strip','edge16','edge80','full']);
}
console.log('OK');
