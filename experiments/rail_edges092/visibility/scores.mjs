import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
export function read(path){
    const [first,...lines]=readFileSync(path,'utf8').trim().split(/\r?\n/), header=first.split(',');
    return lines.map(l=>{
        const cols=l.split(',');
        assert.equal(cols.length,header.length,path);
        return Object.fromEntries(cols.map((v,i)=>[header[i],v!==''&&Number.isFinite(+v)?+v:v]));
    });
}
const sum=(r,k)=>r.reduce((s,a)=>s+a[k],0);
const pct=(a,b)=>b?(100*(a/b-1)).toFixed(5):String(a-b);
export function summary(path,rows,keys){
    const tag=a=>[a.background,a.style,a.velocity,a.scene,a.start,a.n,a.j].join('/');
    const base=rows.filter(a=>a.version==='base');
    assert.equal(new Set(base.map(tag)).size,base.length);
    console.log(path,base.length,...keys,'WORST', 'scene/style/v/.../n/j');
    for(const v of new Set(rows.map(a=>a.version))){
        if(v==='base')continue;
        const list=rows.filter(a=>a.version===v);
        assert.equal(list.length,base.length);
        let worst=-Infinity, idx=-1;
        for(const [i,a] of list.entries()){
            assert.equal(tag(a),tag(base[i]));
            const k=keys[0],d=base[i][k]?100*(a[k]/base[i][k]-1):0;
            if(d>worst){worst=d;idx=i}
        }
        console.log(v,...keys.map(k=>pct(sum(list,k),sum(base,k))),worst.toFixed(4),tag(list[idx]));
    }
}
for(const path of process.argv.slice(2)){
    const all=read(path);
    if('adapter' in all[0]){
        for(const v of new Set(all.map(a=>a.variant))){
            const xs=all.filter(a=>a.variant===v);
            console.log(path,v,Math.max(...xs.map(a=>a.maxAligned)),sum(xs,'largeAligned'),sum(xs,'upper80'));
        }
    }else if('rails' in all[0])summary(path,all,['rails','border','post','fixed','full']);
    else summary(path,all,['strip','edge16','edge80','full']);
}
