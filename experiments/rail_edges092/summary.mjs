import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
const [group,...files]=process.argv.slice(2);
const entries=new Map(), rows=[];
for(const file of files) {
 const [first,...lines]=readFileSync(file,'utf8').trim().split(/\r?\n/);
 const columns=first.split(',');
 for(const line of lines) {
  const r=Object.fromEntries(line.split(',').map((s,i)=>[columns[i],isNaN(+s)?s:+s]));
  if('flow0' in r) {rows.push(r);continue;}
  const id=[file,r.scene,r.n,r.start,r.j].join('/');
  if(r.version==='base') {assert(!entries.has(id)); entries.set(id,r);}
  else {r.base=entries.get(id);assert(r.base && r.base.pixels===r.pixels); rows.push(r);}
 }
}
assert(rows.length>0,'Expected at least one pair');
const by=new Map();
for(const r of rows) {
 const key=[r.version,...group.split(',').filter(s=>s!='all').map(s=>r[s])].join(',');
 if(!by.has(key)) by.set(key,[]);
 by.get(key).push(r);
}
function pct(a,b) {return b?((a/b-1)*100).toFixed(4):'-';}
function q(a,p) {
 a.sort((x,y)=>x-y);
 const i=p*(a.length-1), j=Math.floor(i);
 return (a[j]+(a[Math.ceil(i)]-a[j])*(i-j)).toFixed(5);
}
const timing='flow0' in rows[0];
const fields=['full','edge16','edge80','box','strip','gradient','temporal','edgeTime','fixed'];
const split=group==='all'?[]:group.split(',');
console.log(['version',...split,'count',...(timing?['base50','base95','test50','test95','diff50','diff95','flowDiff50']:
 ['changedFrames',...fields,'stripBetter','stripWorse','worstBox','worstAt','worstStrip','stripAt'])].join(','));
for(const [key,items] of by) {
 if(timing) {
  const a=items.map(r=>r.flow0+r.fusion0),b=items.map(r=>r.flow1+r.fusion1);
  const d=b.map((v,i)=>v-a[i]);
  console.log([key,a.length,...[a,b,d].flatMap(v=>[q(v,.5),q(v,.95)]),q(items.map(r=>r.flow1-r.flow0),.5)].join(','));
  continue;
 }
 const sum=f=>items.reduce((s,r)=>s+f(r),0);
 const rel=fields.map(k=>pct(sum(r=>r[k]),sum(r=>r.base[k])));
 const worst=k=>{
  const r=items.filter(v=>v.base[k]>0).sort((a,b)=>b[k]/b.base[k]-a[k]/a.base[k])[0];
  return r?[pct(r[k],r.base[k]),[r.scene,r.n,r.start+r.j].join('/')]:['-','-'];
 };
 console.log([key,items.length,sum(r=>+(r.changed>0)),...rel,sum(r=>+(r.strip<r.base.strip)),sum(r=>+(r.strip>r.base.strip)),...worst('box'),...worst('strip')].join(','));
}
