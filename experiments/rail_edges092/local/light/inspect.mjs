// Keep this page private. It contains crops of recordings from the local cache.
import {readFileSync,writeFileSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {strict as assert} from 'node:assert';
const [header,...lines]=readFileSync('light-pictures.csv','utf8').trim().split(/\r?\n/);
const titles=['密集细栏 · 上轮最差','亮色粗栏 · 本轮退步','街道背景 · 新增回归','木栏 · 第 701 帧','木栏 · 第 701 帧','金属围栏 · 第 109 帧'];
const rows=lines.map((s,i)=>{
    const r=Object.fromEntries(s.split(',').map((v,k)=>[header.split(',')[k],isNaN(+v)?v:Number(v)]));
    const pixels=readFileSync('sample'+i+'.rgbm'),size=r.w*r.h;
    assert.equal(pixels.length,13*size);
    for(const [k,name] of ['base','shield','light'].entries()){
        let total=0,count=0,changed=0;
        for(let j=0;j<size;j++){
            if(pixels[12*size+j]!==1)continue;
            count++;
            let different=false;
            for(let c=0;c<3;c++){
                const p=3*j+c,v=pixels[k*3*size+p];
                total+=Math.abs(v-pixels[9*size+p]);
                if(v!==pixels[p])different=true;
            }
            if(different)changed++;
        }
        if(k===2) r.changed=changed;
        assert.equal(total,r[name]);assert.equal(count,r.pixels);
    }
    r.title=titles[i];r.data=gzipSync(pixels).toString('base64');
    return r;
});
assert.equal(rows.length,6);
writeFileSync('inspect.html',`<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>栏杆与遮挡复测 · Frayxel</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1540px;padding:20px 3vw;background:#10171d;color:#edf4f7;font:15px/1.55 system-ui}
h1{font-size:24px;margin:0}p{margin:10px 0;color:#beced6}header,nav,h2{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
header,h2{justify-content:space-between}
select,button{font:inherit;border:1px solid #45616e;color:inherit;background:#1b2b34;border-radius:6px;padding:6px;cursor:pointer}
button:hover{background:#2c515e}
main{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px}
h2{font-size:16px;font-weight:500;margin:2px 0}
span{color:#9adee1}canvas{display:block;width:100%;image-rendering:pixelated}
#detail{font-variant-numeric:tabular-nums}small{color:#a7bfc9}label{cursor:pointer}input{accent-color:#79d6cf}
@media(max-width:740px){main{grid-template-columns:1fr}select{max-width:100%}}
</style>
<header><h1>栏杆与遮挡复测</h1><span>Frayxel · D3D11 SDR · 标准档</span></header>
<p>前 3 例在游戏背景上叠加了栏杆、遮挡柱与固定图案。后 3 例来自原片。正值表示相对正式版退步。</p>
<nav><button id="prev">←</button><select id="pick" aria-label="测试样本"></select><button id="next">→</button>
<select id="mode" aria-label="查看方式"><option>原图</option><option>与参考差异 × 8</option><option>与正式版差异 × 12</option></select>
<label><input type="checkbox" id="mask"> 仅突出评分区域</label></nav>
<p id="detail">载入样本中</p>
<main>
<section><h2>正式版 668cb01<span></span></h2><canvas></canvas></section>
<section><h2>参考帧<span></span></h2><canvas></canvas></section>
<section><h2>第二轮 · 局部亮度保护<span></span></h2><canvas></canvas></section>
<section><h2>第三轮 · 周期性与反向光流<span></span></h2><canvas></canvas></section>
</main>
<p><small>亮度越高表示放大后的差异越大。合成样本只统计实际可见的栏杆像素，实录样本按手工标注的窄条统计。对照页仅供本机复核。</small></p>
<script>
const rows=${JSON.stringify(rows)};
const $=id=>document.getElementById(id),pick=$('pick');
rows.forEach((r,i)=>pick.add(new Option(r.n+'× · '+r.title,i)));
async function draw(){
 const r=rows[pick.selectedIndex];
 if(!r.bytes){
  const bytes=Uint8Array.from(atob(r.data),c=>c.charCodeAt(0));
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  r.bytes=new Uint8Array(await new Response(stream).arrayBuffer());
  if(rows[pick.selectedIndex]!==r)return;
 }
 const b=r.bytes,size=r.w*r.h,mode=$('mode').selectedIndex;
 $('detail').textContent=r.scene+' · '+(r.style<0?'实录窄条':'合成栏杆')+' · 第三轮在评分区改动 '+r.changed+' / '+r.pixels+' 个像素';
 document.querySelectorAll('canvas').forEach((el,i)=>{
  const k=[0,3,1,2][i],key=['base','shield','light'][k];
  el.width=r.w;el.height=r.h;
  const ctx=el.getContext('2d'),img=ctx.createImageData(r.w,r.h);
  for(let j=0;j<size;j++){
   const fade=$('mask').checked && b[size*12+j]!==1?.15:1;
   for(let c=0;c<3;c++){
    const p=3*j+c,v=b[3*k*size+p];
    let a=v;
    if(mode===1 && k!==3)a=8*Math.abs(v-b[size*9+p]);
    if(mode===2 && (k===1||k===2))a=12*Math.abs(v-b[p]);
    img.data[j*4+c]=Math.min(255,a)*fade;
   }
   img.data[j*4+3]=255;
  }
  ctx.putImageData(img,0,0);
  const change=100*(r[key]/r.base-1);
  el.parentElement.querySelector('span').textContent=k===0?'MAE '+(r.base/(r.pixels*3)).toFixed(3):k===3?(r.style<0?'真实中间帧':'合成参考'):(change>0?'+':'')+change.toFixed(3)+'%';
 });
}
for(const id of ['pick','mode','mask']) $(id).onchange=draw;
function jump(d){pick.selectedIndex=(pick.selectedIndex+d+rows.length)%rows.length;draw()}
$('next').onclick=()=>jump(1);$('prev').onclick=()=>jump(-1);
draw().catch(()=>{$('detail').textContent='请使用支持 gzip 解压的新版本浏览器'});
</script></html>`);
