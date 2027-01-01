import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {join} from 'node:path';
const prior=process.argv[2];
function read(file,dir='.') {
    const [h,...lines]=readFileSync(join(dir,file+'.csv'),'utf8').trim().split(/\r?\n/);
    const fields=h.split(',');
    return lines.map(l=>{
        const x=l.split(',');
        assert.equal(x.length,fields.length);
        return Object.fromEntries(fields.map((k,i)=>[k,isNaN(+x[i])?x[i]:Number(x[i])]));
    });
}
const sum=(a,k)=>a.reduce((t,r)=>t+r[k],0);
const rel=(a,b,k)=>((sum(a,k)/sum(b,k)-1)*100).toFixed(5);
const key=r=>[r.scene,r.n,r.start,r.j].join('/');
const q=(arr,p)=>{
    arr.sort((x,y)=>x-y);
    const x=(arr.length-1)*p,i=Math.floor(x);
    return (arr[i]+(x-i)*(arr[Math.ceil(x)]-arr[i])).toFixed(5);
};
for(const tier of [0,2]) {
    for(const [group,n] of [['valid',2125],['tune',750],['general',648],['stress',162]]) {
        const a=read('light-'+group+tier),b=read(group+tier,prior);
        assert.equal(a.length,2*n);
        const lookup=new Map(b.filter(r=>r.version==='base').map(r=>[key(r),r]));
        assert.equal(lookup.size,n);
        const light=a.filter(r=>r.version==='light'),base=a.filter(r=>r.version==='base');
        assert.equal(light.length,n);assert.equal(base.length,n);
        base.forEach((r,i)=>{
            assert.deepEqual(r,lookup.get(key(r)));
            lookup.delete(key(r));
            assert.equal(key(light[i]),key(r));
            if(!light[i].changed)for(const field of ['strip','full','edge80','box'])assert.equal(light[i][field],r[field]);
        });
        if(group==='valid'){
            console.log(tier,'changed outputs',light.filter(r=>r.changed).length,'of',n);
            for(const scale of [2,4,6]){
                const v=light.filter(r=>r.n===scale),u=base.filter(r=>r.n===scale);
                assert.equal(v.filter(r=>r.pixels).length,30);
                console.log(scale,'full/80/strip',...['full','edge80','strip'].map(k=>rel(v,u,k)),
                    'strip better/worse',v.filter((r,i)=>r.strip<u[i].strip).length,v.filter((r,i)=>r.strip>u[i].strip).length);
            }
        }
    }
    for(const group of ['masked','reserve']){
        const rows=read('light-'+group+tier);
        assert.equal(rows.length,1296);
        if(group==='masked'){
            const same=read('masked'+tier,prior).filter(r=>r.version!=='candidate');
            assert.deepEqual(rows.filter(r=>r.version!=='light'),same);
        }
        const b=rows.filter(r=>r.version==='base'&&r.background!=='plain');
        for(const version of ['shield','light']){
            const a=rows.filter(r=>r.version===version&&r.background!=='plain');
            assert.equal(a.length,b.length);
            const deltas=a.map((r,i)=>{
                for(const k of ['background','style','velocity','n','j','area','rimArea'])assert.equal(r[k],b[i][k]);
                return 100*(r.rails/b[i].rails-1);
            });
            console.log(tier,group,version,'rail / border / post / fixed / full',
                ...['rails','border','post','fixed','full'].map(k=>rel(a,b,k)),
                'worst',Math.max(...deltas).toFixed(4));
        }
    }
    const timings=read('light-activity'+tier);
    assert.equal(timings.length,600);
    for(const mode of ['active','skip']) {
        const sub=timings.filter(r=>(mode==='active')===(r.gate>0));
        for(const n of [2,4,6]) {
            const a=sub.filter(r=>r.n===n);
            if(!a.length) continue;
            const d=a.map(r=>r.flow1+r.fusion1-r.flow0-r.fusion0);
            console.log(tier,mode,n,a.length,q(d,.5),q(d,.95));
        }
    }
}
const pictures=read('light-pictures');
assert.equal(pictures.length,6);
for(const file of ['light-backends','light-amd']){
    const rows=read(file);
    assert.equal(rows.length,12);
    const reference=read(file.replace('light-','base-'));
    assert.equal(reference.length,12);
    for(let i=0;i<rows.length;i++){
        const r=rows[i],b=reference[i];
        for(const k of ['scene','n','start','api','adapter','card','frames'])assert.equal(r[k],b[k]);
        if(r.scene==='overlay')console.log(file,r.api,'rail change',((r.stripError/b.stripError-1)*100).toFixed(4),'max',b.max,r.max);
    }
    if(file==='light-backends'){
        for(const r of rows.filter(r=>r.api==='d3d11')){
            const image=pictures.find(s=>r.scene==='overlay'?s.scene==='c191705_654':s.scene===r.scene&&s.n===r.n&&s.style<0);
            assert.equal(r.stripError,image.light);
        }
    }
    console.log(file,'max channel difference',Math.max(...rows.map(r=>r.max)));
}
console.log('Baseline and coverage verification passed');
