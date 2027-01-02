import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [,,dir='.',mode='marked',reference]=process.argv;
const variants=[...new Set(read(join(dir,mode+'0.csv')).map(r=>r.version))].filter(v=>!['base','control'].includes(v));
assert(['present,history,cycle,local','present,history,turn,layer','present,history,support,ridge',
        'present,history,nearby,paired','present,history,cross,corroborate'].includes(variants.join(',')));
function read(file){
    const [head,...lines]=readFileSync(file,'utf8').trim().split(/\r?\n/),keys=head.split(',');
    return lines.map(line=>{
        const cells=line.split(',');
        assert.equal(cells.length,keys.length);
        return Object.fromEntries(keys.map((k,i)=>{
            const s=cells[i];
            if(['scene','kind','version'].includes(k))return [k,s];
            assert(s!=='' && Number.isFinite(+s));
            return [k,+s];
        }));
    });
}
const key=r=>[r.scene,r.n,r.start,r.j,r.style,r.speed].join('/');
const sum=(rows,k)=>rows.reduce((s,r)=>s+r[k],0);
const pct=(a,b)=>b?(100*(a/b-1)).toFixed(5):'-';
const quant=(a,q)=>a.toSorted((x,y)=>x-y)[Math.ceil(a.length*q)-1].toFixed(5);
const versions=(rows,v)=>rows.filter(r=>r.version===v);
function timing(rows){
    assert.equal(rows.length,720);
    for(const v of variants)for(const n of [2,4,6]){
        const r=versions(rows,v).filter(s=>s.n===n);
        assert.equal(r.length,60);
        assert(r.every((s,i)=>s.i===i && Math.min(s.flow0,s.flow1,s.fusion0,s.fusion1)>0));
        const a=r.map(s=>s.flow0+s.fusion0),b=r.map(s=>s.flow1+s.fusion1);
        const d=b.map((x,i)=>x-a[i]);
        console.log(v,n,'base/test/delta P50, delta P95',quant(a,.5),quant(b,.5),quant(d,.5),quant(d,.95));
    }
}
function report(label,rows){
    const b=versions(rows,'base'),metric=mode==='sequence'?'edgeTime':mode==='general'?'edge80':'rim';
    const fields=['rim','roi','edge80','full','gradient','post','fixed','background','edgeTime','rimTime'];
    console.log(label,b.length,...fields,'|',metric,'better/same/worse worst % | sample | max change');
    for(const v of variants){
        const a=versions(rows,v);
        const ds=a.map((r,i)=>({id:key(r),delta:r[metric]/b[i][metric]-1}))
            .filter(r=>Number.isFinite(r.delta)).sort((s,t)=>t.delta-s.delta);
        const hist=[-1,0,1].map(k=>ds.filter(r=>Math.sign(r.delta)===k).length);
        console.log(v,...fields.map(k=>pct(sum(a,k),sum(b,k))),hist.join('/'),(100*ds[0].delta).toFixed(5),ds[0].id,
            Math.max(...a.map(r=>r.maxChange)));
        if(!label.includes(' ')){
            const changes=new Map();
            a.forEach((r,i)=>changes.set(r.scene,(changes.get(r.scene)??0)+r[metric]-b[i][metric]));
            const strongest=[...changes].sort((x,y)=>x[1]-y[1])[0][0];
            const rest=r=>r.scene!==strongest;
            const post=a.map((r,i)=>({id:key(r),d:r.post/b[i].post-1})).filter(r=>Number.isFinite(r.d)).sort((p,q)=>q.d-p.d)[0];
            console.log('  excluding',strongest,pct(sum(a.filter(rest),metric),sum(b.filter(rest),metric)),
                'post worst',post?(100*post.d).toFixed(4):'-',post?.id??'-','active',a.filter(r=>r.changed).length);
        }
    }
}
const shapes=[];
for(const tier of [0,2]){
    const rows=read(join(dir,mode+tier+'.csv'));
    console.log('tier',tier);
    if(mode==='time'){timing(rows);continue;}
    const b=versions(rows,'base');
    const count={smoke:36,stress:648,marked:117,sequence:380,offset:324,general:408}[mode];
    assert.equal(b.length,count);
    assert.equal(rows.length,count*6);
    assert.equal(new Set(b.map(r=>r.kind+key(r))).size,count);
    shapes.push(b.map(r=>[key(r),r.kind,r.area,r.rimArea]));
    for(const v of ['base','control',...variants]){
        const a=versions(rows,v);
        assert.equal(a.length,count);
        a.forEach((r,i)=>{
            const ref=b[i];
            assert.equal(key(r),key(ref));
            assert.equal(r.kind,ref.kind);
            assert.equal(r.full,r.roi+r.post+r.fixed+r.background);
            assert.equal(r.area,ref.area);
            assert.equal(r.rimArea,ref.rimArea);
            assert.equal(r.innerChanged,0);
            assert.equal(r.full-r.edge80,ref.full-ref.edge80);
            assert.equal(r.roi-r.rim,ref.roi-ref.rim);
            assert(r.rimChanged<=r.rimArea && r.rimChanged<=r.changed);
            assert(r.j>0 && r.j<r.n && r.start>=r.n);
            if(v==='control'||(v!=='present'&&r.kind==='reset'))assert.deepEqual({...r,version:'base'},ref);
        });
    }
    if(mode==='general'){
        assert.equal(new Set(b.map(r=>r.scene)).size,72);
        assert(b.every(r=>r.kind===mode&&r.start===r.n));
        report(mode,rows);
        for(const n of [2,4,6]){
            const subset=rows.filter(r=>r.n===n);
            assert.equal(subset.length,6*(n===2?72:42)*(n-1));
            report(mode+' '+n+'x',subset);
        }
    }else if(mode==='marked'||mode==='sequence'){
        assert.equal(new Set(b.map(r=>r.scene)).size,mode==='marked'?13:5);
        if(mode==='marked'){
            assert.equal(b.filter(r=>r.rimArea>0).length,84);
            if(reference){
                const old=new Map(versions(read(join(reference,'images-all'+tier+'.csv')),'base').map(r=>[key(r),r]));
                for(const r of b)for(const k of ['full','edge80','roi','rim','area','rimArea','gradient'])
                    assert.equal(old.get(key(r))[k],r[k],key(r)+' '+k);
                console.log('reference matched',b.length);
            }
        }else{
            for(const scene of new Set(b.map(r=>r.scene))){
                const s=rows.filter(r=>r.scene===scene);
                for(const n of [4,6]){
                    const phases=versions(s,'base').filter(r=>r.n===n).map(r=>r.start+r.j);
                    const expected=Array.from({length:47},(_,i)=>25+i).filter(i=>i%n);
                    assert.deepEqual(phases,expected);
                }
                console.log(scene,'edgeTime/edge80 %',...['edgeTime','edge80'].map(k=>
                    pct(sum(versions(s,'history'),k),sum(versions(s,'base'),k))));
            }
        }
        report(mode,rows);
        for(const n of new Set(b.map(r=>r.n)))report(mode+' '+n+'x',rows.filter(r=>r.n===n));
    }else{
        const coast=rows.filter(r=>r.kind==='coast');
        const kinds=mode==='offset'?['coast','partial','slower']:['coast','reverse','paused','reset'];
        for(const k of kinds){
            const subset=rows.filter(r=>r.kind===k);
            assert.equal(subset.length,rows.length/kinds.length);
            for(const v of ['base','present'])
                assert.deepEqual(versions(subset,v).map(r=>({...r,kind:'coast'})),versions(coast,v));
            if(k==='paused')assert(subset.every(r=>r.version==='present'||r.changed===0));
            if(k==='reverse'){
                for(const field of ['rim','post']){
                    const a=versions(subset,'history'),base=versions(subset,'base');
                    const i=a.map((r,j)=>({j,d:r[field]/base[j][field]-1})).sort((x,y)=>y.d-x.d)[0].j;
                    console.log('worst reversal',field,key(a[i]),'base/coast/reverse/'+variants.slice(2).join('/'),
                        base[i][field],versions(coast,'history')[i][field],a[i][field],
                        ...variants.slice(2).map(v=>versions(subset,v)[i][field]));
                }
            }
            report(k,subset);
        }
    }
}
if(shapes.length)assert.deepEqual(...shapes);
console.log('OK');
