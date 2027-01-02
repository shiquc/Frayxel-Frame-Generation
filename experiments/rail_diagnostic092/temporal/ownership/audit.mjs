import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [,,dir,prior,onlyMode,onlyStudy,onlyTier]=process.argv;
const key=r=>[r.scene,r.kind,r.start,r.n,r.j,r.style,r.speed].join('/');
const fields=['visible','sampled','shift','bar','pixels','better','worse','gain','loss','base','test'];
const sum=(rows,name)=>rows.reduce((s,r)=>s+r[name],0);
const pct=(x,y)=>y?(100*x/y).toFixed(4):'-';
function read(path){
    const [head,...lines]=readFileSync(path,'utf8').trim().split(/\r?\n/),keys=head.split(',');
    return lines.map(line=>{
        const cells=line.split(',');
        assert.equal(cells.length,keys.length,path);
        return Object.fromEntries(cells.map((x,i)=>{
            if(['scene','kind','region','version'].includes(keys[i]))return [keys[i],x];
            assert(x && Number.isFinite(+x));
            return [keys[i],+x];
        }));
    });
}
function validate(study,mode,tier){
    const name=mode+tier+'.csv',path=join(dir,study,name);
    assert(readFileSync(path).equals(readFileSync(join(prior,study,name))),'Output changed '+path);
    const scores=read(path),rows=read(join(dir,study,'trace-'+name));
    const versions=study==='profile'?['history','support','ridge']:['history','turn','layer'];
    const baselines=scores.filter(r=>r.version==='base');
    assert.equal(baselines.length,{smoke:36,stress:648,offset:324}[mode]);
    const refs=new Map(baselines.map(r=>[key(r),r]));
    const byOutput=new Map(),seen=new Set();
    for(const r of rows){
        for(const field of fields)assert(Number.isSafeInteger(r[field])&&r[field]>=0);
        assert(versions.includes(r.version)&&['rim','post'].includes(r.region));
        assert(r.sampled<4 && r.visible<5 && r.shift<5 && r.bar<3);
        if(r.bar)assert(r.region==='rim' && r.sampled<2);
        if(r.region==='post')assert(r.shift<4);
        assert.equal(r.test-r.base,r.loss-r.gain);
        assert(r.pixels>0 && r.better+r.worse<=r.pixels && r.gain>=r.better && r.loss>=r.worse);
        assert(r.gain<=r.base && r.loss<=r.test);
        const id=key(r)+'/'+r.version+'/'+r.region;
        const label=[id,r.visible,r.sampled,r.shift,r.bar].join('/');
        assert(!seen.has(label));seen.add(label);
        if(!byOutput.has(id))byOutput.set(id,[]);
        byOutput.get(id).push(r);
    }
    for(const r of scores)if(versions.includes(r.version)){
        const ref=refs.get(key(r));
        for(const region of ['rim','post']){
            const id=key(r)+'/'+r.version+'/'+region;
            const parts=byOutput.get(id)??[];
            assert.equal(sum(parts,'loss')-sum(parts,'gain'),r[region]-ref[region],id);
            assert(sum(parts,'base')<=ref[region] && sum(parts,'test')<=r[region]);
            if(region==='rim')assert.equal(sum(parts,'pixels'),r.rimChanged,id);
            byOutput.delete(id);
        }
    }
    assert.equal(byOutput.size,0);
    console.log('matched',study,mode,tier,rows.length,'bins');
    return {rows,baselines,versions};
}
function summary(region,base,rows,version,verbose){
    const gain=sum(rows,'gain'),loss=sum(rows,'loss'),denom=sum(base,region);
    if(!denom||!rows.length)return;
    const filters={
        all:r=>true,
        rejectAbsent:r=>r.sampled!==3,
        supported:r=>r.sampled<2,
        mixed:r=>r.sampled===2,
        absent:r=>r.sampled===3,
        bothPure:r=>r.sampled===0,
        visible:r=>r.visible<2,
        visibleMiss:r=>r.visible<2 && r.sampled>=2,
        hiddenMiss:r=>r.visible>=2 && r.visible!==4 && r.sampled>=2,
        outsideMiss:r=>r.visible===4 && r.sampled>=2,
        accurate:r=>r.shift<2,
        supportedAccurate:r=>r.sampled<2 && r.shift<2,
        supportedFar:r=>r.sampled<2 && r.shift>=2,
        sameBar:r=>r.bar===1,
        wrongBar:r=>r.bar===2
    };
    for(const [group,filter] of Object.entries(filters)){
        if(!verbose&&!['all','supported','visibleMiss','supportedAccurate','wrongBar'].includes(group))continue;
        const subset=rows.filter(filter);
        if(!subset.length)continue;
        const plus=sum(subset,'gain'),minus=sum(subset,'loss');
        const totals=new Map(base.map(r=>[key(r),0]));
        for(const r of subset)totals.set(key(r),totals.get(key(r))+r.loss-r.gain);
        const deltas=base.map(r=>({id:key(r),d:totals.get(key(r))/r[region]}))
            .filter(r=>Number.isFinite(r.d)).sort((a,b)=>b.d-a.d);
        console.log(version,region,group,sum(subset,'pixels'),plus,minus,pct(plus,gain),pct(minus,loss),
            pct(minus-plus,denom),pct(deltas[0].d,1),deltas[0].id);
    }
}
console.log('version region subset changed gain loss gainShare lossShare pooledDelta worstDelta worstId (percent)');
for(const mode of onlyMode?[onlyMode]:['smoke','stress','offset'])for(const tier of onlyTier?[+onlyTier]:[0,2]){
    let shared;
    for(const study of onlyStudy?[onlyStudy]:['invalidation','profile']){
        const {rows,baselines,versions}=validate(study,mode,tier);
        const history=rows.filter(r=>r.version==='history');
        if(shared){
            assert.equal(history.length,shared.length);
            history.forEach((r,i)=>assert.deepEqual(r,shared[i]));
        }
        if(mode!=='smoke')for(const kind of new Set(rows.map(r=>r.kind))){
            console.log(study,mode,tier,kind);
            const base=baselines.filter(r=>r.kind===kind);
            for(const version of shared?versions.slice(1):versions){
                for(const region of ['rim','post']){
                    const subset=rows.filter(r=>r.region===region && r.kind===kind && r.version===version);
                    summary(region,base,subset,version,version==='history'||version==='layer');
                }
            }
        }
        shared=history;
    }
}
console.log('OK');
