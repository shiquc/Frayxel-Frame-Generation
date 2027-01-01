// Local only. Takes the unscaled RGB triplets emitted by bench examples.
import {readFileSync,writeFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
function table(name) {
    const [h,...lines]=readFileSync(name,'utf8').trim().split(/\r?\n/);
    const keys=h.split(',');
    return lines.map(l=>Object.fromEntries(l.split(',').map((v,i)=>[keys[i],isNaN(+v)?v:+v])));
}
const marks=table('examples.csv');
const results=[...table('final-nine0.csv'),...table('stress0.csv')];
const names={overlay1:'固定图案',reverse1:'反向横移',partial1:'半屏栏杆',
    f126878_532:'高速驶入护栏',c374417_420:'转弯处围栏',s196949_670:'远处木栏',
    c191705_390:'街边矮栏',s196949_1300:'格挡与横栏',c374417_870:'夜间高架',
    c191705_654:'车流与隔离桩',s207921_1160:'平台木栏',c96281_900:'路边隔离桩'};
for(const m of marks) {
    const pair=results.filter(r=>r.scene===m.scene && r.n===m.n && r.start+r.j===m.frame);
    assert.equal(pair.length,2);
    const [base,test]=pair;
    assert.equal(base.version,'base');
    assert.equal(test.version,'candidate');
    m.real=!!base.pixels;
    m.metric=m.real?'贴栏窄条':base.fixed?'固定图案区':'外圈 16 px';
    const key=m.real?'strip':base.fixed?'fixed':'edge16';
    m.value=100*(test[key]/base[key]-1);
    m.title=names[m.scene];
    if(m.real) m.frame+=Number(m.scene.split('_')[1]);
}
const cases=[];
for(const n of [2,4,6]) {
    const sorted=marks.filter(m=>m.real && m.n===n).sort((a,b)=>a.value-b.value);
    assert.equal(sorted.length,27);
    [0,13,26].forEach((i,k)=>cases.push({...sorted[i],rank:['改善最多','中位','退步最多'][k]}));
}
cases.push(...marks.filter(m=>!m.real).map(m=>({...m,rank:'合成压力测试'})));
for(const c of cases) {
    const data=readFileSync(c.file);
    assert.equal(data.length,c.width*c.height*9);
    c.rgb=data.toString('base64');
}
const html=`<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frayxel · 栏杆与边缘对照</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:3vw;background:#10161b;color:#f0f4f7;font:16px/1.65 system-ui;max-width:2000px}
h1{font-size:clamp(19px,3vw,35px);font-weight:600;margin:0 0 8px}p{color:#b0c1cc;margin:10px 0}
select,button{background:#17252d;color:inherit;padding:9px;border:1px solid #415562;border-radius:7px;font:inherit}
button{cursor:pointer}button:hover{background:#295265}header,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
nav{margin:24px 0 12px}header span{color:#96d3e2;margin-left:auto}#detail{font-size:18px;color:#dae6ed}
main{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:15px 0}
main div{overflow:auto}canvas{display:block;width:100%;image-rendering:pixelated;background:#111;margin:6px 0}
label{cursor:pointer}input{accent-color:#80c9dc}small{color:#93b4c2}
@media(max-width:800px){main{grid-template-columns:1fr}header span{margin-left:0}select{max-width:100%}}
</style>
<header><h1>栏杆与边缘对照</h1><span>Frayxel · 668cb01 · D3D11 SDR 标准档</span></header>
<p>九段实录中，每个倍率按 27 处贴栏窄条的误差变化排序。末尾另列三个合成测试。</p>
<nav><button id="prev">←</button><select id="pick"></select><button id="next">→</button>
<label><input type="checkbox" id="diff"> 查看绝对误差 × 8</label></nav>
<div id="detail"></div>
<main><div>当前版本<canvas></canvas></div><div>候选版本<canvas></canvas></div><div>真实中间帧 / 合成参考<canvas></canvas></div></main>
<p id="note"></p><small>裁切范围比评分区稍大。误差模式下，前两列越亮表示与参考差异越大。屏幕尺寸会影响显示比例。仅供本机复核。</small>
<script>
const items=${JSON.stringify(cases)};
const pick=document.getElementById('pick'),diff=document.getElementById('diff');
items.forEach((m,i)=>pick.add(new Option(m.n+'× · '+m.rank+' · '+m.title,i)));
function draw(){
 const m=items[pick.selectedIndex],s=atob(m.rgb),size=m.width*m.height;
 document.getElementById('detail').textContent=m.metric+' RGB 绝对误差变化 '+(m.value>0?'+':'')+m.value.toFixed(3)+'%';
 document.getElementById('note').textContent=m.real?m.scene.split('_')[0]+' · 原片第 '+m.frame+' 帧（从 0 开始） · '+m.width+' × '+m.height+' px':'640 × 360 合成测试的局部裁切。';
 document.querySelectorAll('canvas').forEach((canvas,k)=>{
  canvas.width=m.width;canvas.height=m.height;
  const ctx=canvas.getContext('2d'),img=ctx.createImageData(m.width,m.height);
  for(let i=0;i<size;i++){
   for(let j=0;j<3;j++){
    const p=i*3+j,v=s.charCodeAt(k*size*3+p);
    img.data[i*4+j]=diff.checked&&k<2?8*Math.abs(v-s.charCodeAt(size*6+p)):v;
   }
   img.data[i*4+3]=255;
  }
  ctx.putImageData(img,0,0);
 });
}
pick.onchange=diff.onchange=draw;
function move(d){pick.selectedIndex=(pick.selectedIndex+d+items.length)%items.length;draw()}
document.getElementById('prev').onclick=()=>move(-1);
document.getElementById('next').onclick=()=>move(1);
draw();
</script></html>`;
writeFileSync('compare.html',html);
