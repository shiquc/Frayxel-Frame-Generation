// Run from the directory containing the second-round CSVs. Pass the
// directory containing the unpacked first-round CSVs as the only argument.
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {strict as assert} from 'node:assert';
const first=process.argv[2];
function read(name,dir='.') {
    const [h,...lines]=readFileSync(join(dir,name+'.csv'),'utf8').trim().split(/\r?\n/);
    const cols=h.split(',');
    return lines.map(line=>{
        const values=line.split(',');
        assert.equal(cols.length,values.length);
        return Object.fromEntries(cols.map((c,i)=>[c,isNaN(+values[i])?values[i]:+values[i]]));
    });
}
const sum=(rows,k)=>rows.reduce((s,r)=>s+r[k],0);
const rel=(rows,b,k)=>((sum(rows,k)/sum(b,k)-1)*100).toFixed(4);
const batch=r=>[r.scene,r.n,r.start].join('/');
const frame=r=>batch(r)+'/'+r.j;
const ev=read('evidence');
assert.equal(ev.length,1265);
assert(ev.every(r=>r.global<.24 && r.band<.4));
console.log('Peak support, global / band',...['global','band'].map(k=>Math.max(...ev.map(r=>r[k]))));
console.log('Strong tiles in best band',...[0,1,2].map(x=>ev.filter(r=>r.strongTiles===x).length));
const movie=read('movie');
assert.equal(movie.length,39);
for(const tier of [0,2]) {
    const old=['final-dev','final-hold','final-nine','final-general'].flatMap(s=>read(s+tier,first));
    const idx=new Map(old.map(r=>[frame(r)+'/'+r.version,r]));
    assert.equal(idx.size,old.length);
    const batches=new Set();
    const seen=new Set();
    for(const [group,count] of [['tune',750],['valid',2125],['general',648]]) {
        const rows=read(group+tier);
        const bases=rows.filter(r=>r.version==='base');
        const test=rows.filter(r=>r.version==='shield');
        assert.equal(bases.length,count);
        assert.equal(test.length,count);
        const aligned=[];
        for(let i=0;i<count;i++) {
            const b=bases[i],s=test[i],k=frame(b);
            assert.equal(k,frame(s));
            assert(!seen.has(k));
            seen.add(k);
            assert.deepEqual(b,idx.get(k+'/base'));
            assert.equal(b.pixels,s.pixels);
            const prior=idx.get(k+'/candidate');
            aligned.push(prior);
            if(group!=='general') {
                batches.add(batch(b));
                assert.equal(group==='tune',['c374417','s196949_670','f126878_532'].includes(b.scene));
            }
            if(!tier && b.scene==='s196949_670' && b.start+b.j===31) {
                const x=movie.find(r=>r.n===b.n && r.frame===701);
                assert.deepEqual([b.strip,prior.strip,s.strip,b.pixels],[x.base,x.first,x.shield,x.pixels]);
            }
        }
        if(group!=='valid') continue;
        for(const n of [2,4,6]) {
            const base=bases.filter(r=>r.n===n);
            for(const comp of [aligned,test]) {
                const a=comp.filter(r=>r.n===n);
                assert.equal(a.filter(r=>r.pixels>0).length,30);
                console.log(tier,n,a[0].version,'full / 80 / strip / temporal',
                    ...['full','edge80','strip','temporal'].map(k=>rel(a,base,k)),
                    'strip wins / losses',a.filter((r,i)=>r.strip<base[i].strip).length,
                    a.filter((r,i)=>r.strip>base[i].strip).length,
                    'MAE',...[base,a].map(rs=>(sum(rs,'strip')/sum(rs,'pixels')/3).toFixed(5)));
            }
        }
    }
    assert.deepEqual(new Set(ev.map(batch)),batches);
    assert.equal(read('time'+tier).length,300);
    const mask=read('masked'+tier);
    assert.equal(mask.length,3*3*16*9);
    for(const kind of ['plain','video']) {
        const all=mask.filter(r=>(r.background==='plain')===(kind==='plain'));
        const b=all.filter(r=>r.version==='base');
        for(const version of ['candidate','shield']) {
            const a=all.filter(r=>r.version===version);
            assert.equal(a.length,b.length);
            const errors=a.map((r,i)=>{
                for(const k of ['background','style','velocity','n','j','area','rimArea']) assert.equal(r[k],b[i][k]);
                return 100*(r.rails/b[i].rails-1);
            });
            console.log(tier,kind,version,'rail / rim / post / fixed / full',
              ...['rails','border','post','fixed','full'].map(k=>rel(a,b,k)),
              'worst rail',Math.max(...errors).toFixed(4));
        }
    }
}
console.log('Verified both rounds against identical baseline scores.');
