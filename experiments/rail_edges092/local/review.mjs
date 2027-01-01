// Run inside the external test folder. Only the HTML file is needed for review.
import {readFileSync,writeFileSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {strict as assert} from 'node:assert';
const [header,...lines]=readFileSync('movie.csv','utf8').trim().split(/\r?\n/);
const rows=lines.map(s=>Object.fromEntries(s.split(',').map((v,i)=>[header.split(',')[i],Number(v)])));
const images=[];
assert.equal(rows.length,39);
for(const n of [2,4,6]){
    const rgb=readFileSync('compare'+n+'.raw');
    assert.equal(rgb.length,324*160*3*4*13);
    const stats=rows.filter(r=>r.n===n);
    for(let j=0;j<13;j++){
        const r=stats[j];
        assert.equal(r.frame,694+j);
        for(const [id,metric] of ['base','first','shield'].entries()){
            let e=0;
            for(let p=0;p<324*160;p++){
                const x=p%324+1596,y=Math.floor(p/324)+386;
                if(x<1612 || x>1912 || Math.abs((y-440)*75-10*(x-1612))>2700)continue;
                for(let c=0;c<3;c++){
                    const k=3*(j*4*324*160+p)+c;
                    e+=Math.abs(rgb[k+id*324*160*3]-rgb[k+3*324*160*3]);
                }
            }
            assert.equal(e,r[metric]);
        }
    }
    images.push({n,stats,str:gzipSync(rgb).toString('base64')});
}
writeFileSync('review.html',`<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><title>木栏退步复测 · Frayxel</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1180px;padding:18px 24px;background:#10171d;color:#f2f5f6;font:15px/1.55 system-ui}
h1{font-size:23px;font-weight:600;margin:0}p{margin:5px 0 10px;color:#afc4ce}
nav,header,footer,h2{display:flex;align-items:center;flex-wrap:wrap;gap:10px}header,h2{justify-content:space-between}
button,select{background:#20303b;border:1px solid #455c66;border-radius:6px;color:inherit;cursor:pointer;padding:6px 11px;font:inherit}
button:hover{background:#305467}input{accent-color:#65dddb;cursor:pointer}
label{cursor:pointer}main{display:grid;grid-template-columns:1fr 1fr;gap:8px 16px}
h2{font-size:15px;font-weight:500;margin:4px 0}span{color:#9adadd;font-variant-numeric:tabular-nums}
canvas{width:100%;display:block;image-rendering:pixelated}#scrub{flex:1}footer{margin-top:12px}
small{color:#99adb9}#status{color:#eeb983;margin-left:auto} @media(max-width:600px){main{grid-template-columns:1fr}body{padding:12px}}
</style>
<header><h1>远处木栏 · 第 701 帧回归</h1><span>《只狼》 · D3D11 SDR · 标准档</span></header>
<p>原片第 694–706 帧，截取右侧 324 × 160 像素。误差按第 701 帧的固定窄条计算，正值表示相对正式版退步。</p>
<nav><select id="n" aria-label="倍率"><option>2</option><option selected>4</option><option>6</option></select>倍
<button id="play">慢放</button><button id="back">上一帧</button><button id="next">下一帧</button>
<button id="reset">回到 701</button><label><input type="checkbox" id="diff">与参考的误差 × 8</label>
<label><input type="checkbox" id="box">标出窄条</label><b id="status">正在载入</b></nav>
<main>
<div><h2>正式版 668cb01<span></span></h2><canvas></canvas></div>
<div><h2>真实中间帧<span></span></h2><canvas></canvas></div>
<div><h2>第一轮 · 四点平滑<span></span></h2><canvas></canvas></div>
<div><h2>第二轮 · 加入局部保护<span></span></h2><canvas></canvas></div>
</main>
<footer>694<input type="range" min="0" max="12" value="7" id="scrub" aria-label="帧号">706</footer>
<small>共用输入帧直通。慢放约 5 帧/秒，支持方向键逐帧查看。放大误差时，越亮表示偏差越大。仅供本机复核。</small>
<script>
const records=${JSON.stringify(images)};
const $=id=>document.getElementById(id), size=324*160;
let timer;
function draw(){
 const item=records.find(r=>r.n===Number($('n').value)),j=Number($('scrub').value),m=item.stats[j];
 if(!item.pixels) return;
 const p=item.pixels,shared=j%item.n===0;
 $('status').textContent='第 '+m.frame+' 帧 · '+(shared?'输入':'插值');
 const errors=[m.base,0,m.first,m.shield];
 document.querySelectorAll('main canvas').forEach((el,id)=>{
  const k=[0,3,1,2][id];
  el.width=324;el.height=160;
  const ctx=el.getContext('2d'),im=ctx.createImageData(324,160);
  for(let i=0;i<size;i++){
   for(let c=0;c<3;c++){
    const t=3*(j*4*size+i)+c,v=p[t+k*3*size];
    im.data[4*i+c]=$('diff').checked && k!==3?8*Math.abs(v-p[t+9*size]):v;
   }
   im.data[4*i+3]=255;
  }
  ctx.putImageData(im,0,0);
  if($('box').checked){
    ctx.strokeStyle='#5efeed';ctx.lineWidth=.8;ctx.beginPath();
    ctx.moveTo(16,18);ctx.lineTo(316,58);ctx.lineTo(316,130);ctx.lineTo(16,90);ctx.closePath();ctx.stroke();
  }
  const change=m.base?100*(errors[id]/m.base-1):0;
  el.parentElement.querySelector('span').textContent=shared?'输入':id===1?'参考':id===0?'MAE '+(m.base/(3*m.pixels)).toFixed(3):(change>0?'+':'')+change.toFixed(3)+'%';
 });
}
function stop(){clearInterval(timer);timer=null;$('play').textContent='慢放'}
function step(d){$('scrub').value=(Number($('scrub').value)+13+d)%13;draw()}
$('play').onclick=()=>{if(timer)return stop();timer=setInterval(()=>step(1),200);$('play').textContent='暂停'};
$('reset').onclick=()=>{stop();$('scrub').value=7;draw()};
$('back').onclick=()=>{stop();step(-1)};$('next').onclick=()=>{stop();step(1)};
$('scrub').oninput=()=>{stop();draw()};
for(const id of ['diff','box','n']) $(id).onchange=draw;
document.onkeydown=e=>{if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();stop();step(e.key==='ArrowRight'?1:-1)}};
Promise.all(records.map(async item=>{
 const compressed=Uint8Array.from(atob(item.str),c=>c.charCodeAt(0));
 const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));
 item.pixels=new Uint8Array(await new Response(stream).arrayBuffer());
})).then(draw).catch(()=>{$('status').textContent='载入失败，请使用新版浏览器'});
</script></html>`);
