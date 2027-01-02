// Build a self-contained metrics table from the two independently audited archives.
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [,,root,output]=process.argv;
const variants=['blend','visible','limited','color','context','support'];
function load(file){
    const [head,...lines]=readFileSync(file,'utf8').trim().split(/\r?\n/);
    const names=head.split(',');
    return lines.map(line=>Object.fromEntries(line.split(',').map((s,i)=>
        [names[i],['scene','version'].includes(names[i])?s:Number(s)])));
}
const key=r=>[r.scene,r.n,r.start,r.j,r.style,r.speed].join('/');
const groups={real:['rim','roi','edge80','full','gradient'],old:['rim','roi','background','gradient','timeRim'],
              extra:['rim','roi','background','gradient','timeRim'],cross:['rim','roi','post','fixed','background','timeRim'],
              general:['edge80','edge16','full']};
const data=[];
for(const tier of [0,2])for(const mode of ['all','cross','general']){
    const maps=new Map();
    for(const family of ['profiles','paths']){
        const rows=load(join(root,family,mode+tier+'.csv'));
        for(const r of rows){
            const id=key(r);
            if(!maps.has(id)) maps.set(id,{});
            const pair=maps.get(id);
            if(pair[r.version])assert.deepEqual(pair[r.version],r);
            pair[r.version]=r;
        }
    }
    assert.equal(maps.size,{all:837,cross:324,general:648}[mode]);
    for(const [id,record] of maps){
        const b=record.base;
        const group=mode!=='all'?mode:b.style===-1?'real':
            ['overlay-c374417_870','overlay-s207921_1160'].includes(b.scene)?'extra':'old';
        assert(variants.every(v=>record[v]));
        for(const metric of groups[group]){
            if(!b[metric])continue;
            data.push([tier,group,b.n,metric,id,b[metric],...variants.map(v=>record[v][metric]-b[metric])]);
        }
    }
}
const rows=[];
for(const tier of [0,2])for(const group in groups)for(const n of [0,2,4,6])for(const metric of groups[group]){
    const subset=data.filter(r=>r[0]===tier && r[1]===group && (n===0||r[2]===n) && r[3]===metric);
    if(!subset.length)continue;
    const baseline=subset.reduce((s,r)=>s+r[5],0);
    const summary=variants.map((v,k)=>{
        const sorted=subset.toSorted((a,b)=>b[k+6]/b[5]-a[k+6]/a[5]);
        const max=sorted[0];
        const counts=[-1,0,1].map(sign=>subset.filter(r=>Math.sign(r[k+6])===sign).length);
        return [100*subset.reduce((s,r)=>s+r[k+6],0)/baseline,...counts,100*max[k+6]/max[5],max[4],max[5],max[k+6]+max[5]];
    });
    rows.push([tier,group,n,metric,summary]);
}
const content=readFileSync(new URL('table.html',import.meta.url),'utf8');
writeFileSync(output,content.replace('/*SUMMARY*/null',JSON.stringify(rows).replaceAll('<','\\u003c')));
console.log('Verified matching baselines. Views:',rows.length);
