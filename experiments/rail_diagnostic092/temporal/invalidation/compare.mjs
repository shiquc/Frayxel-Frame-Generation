// Compare the repeated reference columns without rounding, then
// rank individual regressions in the labeled regions independently.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const [,,dir,old,only,t]=process.argv;
const reference=['base','control','present','history'];
function read(root,mode,tier){
    const [header,...raw]=readFileSync(join(root,mode+tier+'.csv'),'utf8').trim().split(/\r?\n/);
    const keys=header.split(',');
    return raw.map(line=>Object.fromEntries(line.split(',').map((cell,i)=>
        [keys[i],['scene','kind','version'].includes(keys[i])?cell:Number(cell)])));
}
const id=r=>[r.scene,r.kind,r.start,r.n,r.j,r.style,r.speed].join('/');
const pct=x=>(x*100).toFixed(5);
function compare(rows,field){
    const b=rows.filter(r=>r.version==='base');
    for(const v of new Set(rows.map(r=>r.version))){
        if(v==='base'||v==='control'||v==='present')continue;
        const a=rows.filter(r=>r.version===v);
        assert.equal(b.length,a.length);
        let sum=0,delta=0;
        const changes=a.map((r,i)=>{
            assert.equal(id(r),id(b[i]));
            const ref=b[i][field],d=r[field]-ref;
            sum+=ref;delta+=d;
            return {key:id(r),value:d/ref};
        }).filter(x=>Number.isFinite(x.value)).sort((x,y)=>x.value-y.value);
        const worst=changes.at(-1),p95=changes[Math.ceil(.95*changes.length)-1];
        console.log(v,field,pct(delta/sum),pct(p95.value),pct(worst.value),worst.key);
    }
}
for(const tier of t===undefined?[0,2]:[+t]){
    console.log('tier',tier,'variant metric pooled p95 worst (%) sample');
    for(const mode of only?[only]:['smoke','marked','stress','offset','sequence','general']){
        const rows=read(dir,mode,tier);
        const profile=rows.some(r=>r.version==='ridge');
        const radial=rows.some(r=>r.version==='cross');
        const guard=radial || rows.some(r=>r.version==='paired');
        const names=radial?['cross','corroborate']:guard?['nearby','paired']:profile?['support','ridge']:['turn','layer'];
        assert.deepEqual([...new Set(rows.map(r=>r.version))],
            [...reference,...names]);
        if(guard||profile||!['offset','general'].includes(mode)){
            const repeated=r=>reference.includes(r.version);
            const saved=read(old,mode,tier);
            assert(saved.some(r=>r.version===((profile||guard)?'layer':'cycle')));
            const prior=saved.filter(repeated);
            const current=rows.filter(repeated);
            assert.equal(current.length,prior.length,mode+' reference count');
            current.forEach((r,i)=>assert.deepEqual(r,prior[i],mode+' '+id(r)+' '+r.version));
            console.log(mode,'matched',prior.length);
        }
        if(mode==='smoke')continue;
        for(const kind of new Set(rows.map(r=>r.kind))){
            if(['paused','reset'].includes(kind))continue;
            console.log(mode,kind);
            const group=rows.filter(r=>r.kind===kind);
            const fields=['general','sequence'].includes(mode)?['edge80','edgeTime']:mode==='marked'?['rim']:['rim','post'];
            for(const f of fields)compare(group,f);
            if(mode==='general')for(const prefix of ['adapt','showcase','turn']){
                console.log(prefix);
                compare(group.filter(r=>r.scene.startsWith(prefix+'-')),'edge80');
            }
        }
    }
}
