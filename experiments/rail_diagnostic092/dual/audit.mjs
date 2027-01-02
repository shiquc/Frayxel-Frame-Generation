import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join,basename} from 'node:path';
const [,,dir='.',mode='all',prior]=process.argv;
assert(['smoke','all','general','time','cross'].includes(mode));
const variants=basename(dir)==='paths'?['color','context','support']:['blend','visible','limited'];
const key=r=>[r.scene,r.n,r.start,r.j,r.style,r.speed].join('/');
const sum=(a,k)=>a.reduce((s,r)=>s+r[k],0);
const delta=(a,b,k)=>sum(b,k)?((sum(a,k)/sum(b,k)-1)*100).toFixed(5):'-';
const quant=(values,f)=>values.toSorted((a,b)=>a-b)[Math.ceil(f*values.length)-1].toFixed(5);
function read(file){
    const [head,...rows]=readFileSync(file,'utf8').trim().split(/\r?\n/);
    const fields=head.split(',');
    return rows.map(line=>{
        const values=line.split(',');
        assert.equal(values.length,fields.length);
        return Object.fromEntries(fields.map((k,i)=>{
            const v=values[i];
            if(['scene','version'].includes(k))return [k,v];
            assert(v && Number.isFinite(+v));
            return [k,+v];
        }));
    });
}
function times(rows){
    assert.equal(rows.length,540);
    for(const v of variants)for(const n of [2,4,6]){
        const t=rows.filter(r=>r.version===v&&r.n===n);
        assert.equal(t.length,60);
        assert(t.every((r,i)=>r.i===i&&Math.min(r.flow0,r.flow1,r.fusion0,r.fusion1)>0));
        const a=t.map(r=>r.flow0+r.fusion0),b=t.map(r=>r.flow1+r.fusion1);
        const d=a.map((x,i)=>b[i]-x);
        console.log(v,n,'base/test/delta P50, delta P95 (ms)',quant(a,.5),quant(b,.5),quant(d,.5),quant(d,.95));
    }
}
function report(rows,name){
    const b=rows.filter(r=>r.version==='base');
    const fields=['rim','roi','edge16','edge80','full','gradient','timeRim','background','fixed','post'];
    console.log(name,b.length,fields.join(' '),'| rim better/same/worse | worst rim % and key | largest channel change');
    for(const v of variants){
        const a=rows.filter(r=>r.version===v);
        const ds=a.map((r,i)=>({d:100*(r.rim/b[i].rim-1),id:key(r)})).filter(o=>Number.isFinite(o.d));
        const worst=ds.sort((p,q)=>q.d-p.d)[0];
        const hist=[-1,0,1].map(s=>ds.filter(o=>Math.sign(o.d)===s).length);
        console.log(v,...fields.map(k=>delta(a,b,k)),hist.join('/'),worst?.d.toFixed(4)??'-',worst?.id??'-',
                    Math.max(...a.map(r=>r.maxChange)));
        if(name.startsWith('real ')){
            const gains=new Map();
            a.forEach((r,i)=>{
                if(r.rimArea)gains.set(r.scene,(gains.get(r.scene)??0)+r.rim-b[i].rim);
            });
            const [best,change]=[...gains].sort((x,y)=>x[1]-y[1])[0];
            const rest=r=>r.scene!==best;
            console.log('  largest contribution',best,change,'without it %',delta(a.filter(rest),b.filter(rest),'rim'));
        }
        if(['cross','general','real'].includes(name)){
            const keys=name==='cross'?['post','fixed','rim']:name==='general'?['edge80','full']:['edge80','rim'];
            for(const k of keys){
                const x=a.map((r,i)=>({id:key(r),d:r[k]-b[i][k],base:b[i][k],value:r[k]})).filter(o=>o.base>0);
                const rel=x.toSorted((p,q)=>q.d/q.base-p.d/p.base)[0];
                const abs=x.toSorted((p,q)=>q.d-p.d)[0];
                const hist=[-1,0,1].map(s=>x.filter(o=>Math.sign(o.d)===s).length);
                console.log(' ',k,hist.join('/'),'worst %',(100*rel.d/rel.base).toFixed(5),rel.id,rel.base,rel.value,
                            'max added error',abs.d,abs.id);
            }
        }
    }
}
const shapes=[];
for(const tier of [0,2]){
    console.log('Tier',tier);
    const rows=read(join(dir,mode+tier+'.csv'));
    if(mode==='time'){times(rows);continue;}
    const base=rows.filter(r=>r.version==='base');
    assert.equal(base.length,{smoke:18,all:837,general:648,cross:324}[mode]);
    assert.equal(rows.length,base.length*5);
    assert.equal(new Set(base.map(key)).size,base.length);
    shapes.push(base.map(r=>[key(r),r.area,r.rimArea]));
    for(const v of ['base','control',...variants]){
        const a=rows.filter(r=>r.version===v);
        assert.equal(a.length,base.length);
        a.forEach((r,i)=>{
            const b=base[i];
            assert.equal(key(r),key(b));
            assert.equal(r.area,b.area);
            assert.equal(r.rimArea,b.rimArea);
            assert.equal(r.full,r.roi+r.background+r.post+r.fixed);
            assert(r.edge16<=r.edge80 && r.edge80<=r.full && r.rim<=r.edge80 && r.rim<=r.roi);
            assert(r.roiChanged<=r.rimArea && r.roiChanged<=r.changed);
            assert.equal(r.innerChanged,0,'movement outside 80 px: '+key(r));
            assert.equal(r.roi-r.rim,b.roi-b.rim);
            assert.equal(r.full-r.edge80,b.full-b.edge80);
            if(v==='control')assert.deepEqual({...r,version:'base'},b);
            if(v==='base')assert.equal(r.changed,0);
        });
    }
    if(mode==='all'){
        const real=rows.filter(r=>r.style===-1);
        const standard=rows.filter(r=>['plain','overlay-c191705_654','overlay-s196949_670'].includes(r.scene));
        const additional=rows.filter(r=>['overlay-c374417_870','overlay-s207921_1160'].includes(r.scene));
        assert.equal(real.length,117*5);
        assert.equal(standard.length,432*5);
        assert.equal(additional.length,288*5);
        assert.equal(new Set(real.map(r=>r.scene)).size,13);
        assert.equal(real.filter(r=>r.rimArea>0).length,84*5);
        if(prior){
            const old=read(join(prior,'images-all'+tier+'.csv')).filter(r=>r.version==='base');
            assert.equal(old.length,549);
            const map=new Map(base.map(r=>[key(r),r]));
            for(const r of old)for(const k of ['full','edge16','edge80','roi','rim','area','rimArea','gradient','post','fixed'])
                assert.equal(map.get(key(r))[k],r[k],key(r)+' '+k);
            console.log('reference',old.length,'matched');
        }
        for(const [label,group] of [['real',real],['old',standard],['extra',additional]]){
            report(group,label);
            for(const n of [2,4,6])report(group.filter(r=>r.n===n),label+' '+n+'x');
        }
    }else{
        if(mode==='cross'){
            assert.equal(new Set(base.map(r=>r.scene)).size,6);
            for(const label of ['left','right'])report(rows.filter(r=>r.scene.startsWith(label)),label);
        }
        if(mode==='general')assert.equal(new Set(base.map(r=>r.scene)).size,72);
        report(rows,mode);
        for(const n of [2,4,6])report(rows.filter(r=>r.n===n),mode+' '+n+'x');
    }
}
if(shapes.length)assert.deepEqual(...shapes);
console.log('OK');
