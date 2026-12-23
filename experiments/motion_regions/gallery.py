"""Build an offline comparison from unmodified GPU crop strips. No video is bundled."""
from base64 import b64encode
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_regions.build import ROOT


def read(path):
    return "data:image/png;base64," + b64encode(path.read_bytes()).decode("ascii")


def render(first, second, examples, dest):
    if ROOT in dest.parents:
        raise ValueError("Keep the comparison outside the repository")
    entries = []
    for title, tag in [("最终幻想起源 · 斜亮边 · 第 277 帧", "2-277"),
                       ("WWE · 擂台边缘 · 第 197 帧", "7-197")]:
        strip = read(examples/(tag+"-pyramid.png"))
        entries.append([title, [strip], 3, {"pyramid": [0, 2]}])
    for title, tag, frames in [("战神 · 头部", "head", [69, 70]),
                                ("战神 · 肩甲", "shoulder", [69, 70]),
                                ("战神 · 斧刃", "axe", [69, 70]),
                                ("怪物猎人世界 · 亮边", "border", [189, 190, 191]),
                                ("WWE · 擂台绳", "rope", [273, 274, 275])]:
        for i in frames:
            files = [d/f"{tag}-{i}.png" for d in (first, second)]
            a, b = [np.hsplit(cv2.imread(str(p)), 5) for p in files]
            if not all(np.array_equal(a[x], b[y]) for x, y in [(0, 0), (1, 1), (4, 2)]):
                raise ValueError(("Inconsistent control images", tag, i))
            entries.append([f"{title} · 第 {i} 帧", list(map(read, files)), 5,
                            {"dual": [0, 4], "local": [1, 3], "wide": [1, 4],
                             "axis": [0, 2], "pyramid": [0, 3]}])
    dest.write_text(PAGE.replace("DATASET", json.dumps(entries, ensure_ascii=False)), encoding="utf8")


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Frayxel · 运动轮廓对照</title>
<style>
*{box-sizing:border-box}body{background:#081419;color:#ebf4f6;font:16px/1.6 "Microsoft YaHei",sans-serif;
margin:5vh auto;padding:0 3vw;max-width:1510px}h1{font-size:clamp(22px,3vw,36px);margin:.4em 0}
small,em{color:#55eac8;letter-spacing:.1em;font-style:normal}p{color:#adbec7;max-width:80ch}
select,button{font:inherit;color:inherit;background:#10252c;border:1px solid #3e5961;
border-radius:6px;padding:8px 12px;margin:4px 6px 4px 0;max-width:100%;cursor:pointer}
section{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}
figure{margin:0;min-width:0}figcaption{margin-bottom:10px}figure:last-child{color:#55eac8}
.crop{overflow:hidden;outline:1px solid #365058;background:#101c20}
img{display:block;height:auto}body.sharp img{image-rendering:pixelated}
@media(max-width:700px){section{grid-template-columns:1fr}.crop{max-width:420px}}
</style>
<small>FRAYXEL &nbsp; / &nbsp; v0.7.5 &nbsp; · &nbsp; D3D11 &nbsp; · &nbsp; T600</small>
<h1>人物与运动边缘对照</h1>
<select aria-label="选择画面" id="scene"></select><select aria-label="选择实验" id="trial"></select>
<button id="zoom">切换像素显示</button><section id="panel"></section>
<p id="note"></p><p>各列采用相同裁剪位置，浏览器按窗口大小等比例放大。左右方向键切换画面。原片为压缩游戏录像。</p>
<script>
const cases=DATASET, scene=document.querySelector('#scene'), trial=document.querySelector('#trial');
const names={axis:'按方向缩小取样',pyramid:'多层缩小取样',dual:'缩小取样并补搜 8 处',
local:'原范围补搜 8 处',wide:'原范围补搜 48 处'};
cases.forEach(([title],i)=>scene.add(new Option(title,i)));
function show(){
 const [,files,n,opts]=cases[+scene.value], panel=document.querySelector('#panel');
 panel.replaceChildren();
 function add(label,[file,x]){
   const f=document.createElement('figure'), c=document.createElement('figcaption'),
     box=document.createElement('div'), img=new Image();
   c.textContent=label; box.className='crop';img.src=files[file];img.alt=label;
   img.style.width=n*100+'%';img.style.marginLeft=-100*x+'%';box.append(img);
   f.append(c,box);panel.append(f)
 }
 add('录像真实帧',[0,0]);add('正式版 · 标准档',[0,1]);add('实验版 · '+names[trial.value],opts[trial.value]);
 document.querySelector('#note').textContent=[
 '2× · 事后选取的改善区域。斜亮边更连贯，仍有缺口。局部绝对误差下降 32.61%。',
 '4× · 事后选取的退步区域。擂台边缘多出碎块，局部绝对误差增加 35.97%。'
 ][+scene.value]||'固定观察区 · '+(+scene.value<8?'3×':'4×')+'。切换实验版可在相同位置比较不同的搜索方法。'
}
function selectScene(){
 const m=trial.value,opts=cases[+scene.value][3];trial.replaceChildren();
 Object.keys(opts).forEach(k=>trial.add(new Option(names[k],k)));if(m in opts)trial.value=m;show()
}
scene.onchange=selectScene;trial.onchange=show;
document.querySelector('#zoom').onclick=()=>document.body.classList.toggle('sharp');
document.addEventListener('keydown',e=>{
 if(e.target.tagName==='SELECT'||!['ArrowLeft','ArrowRight'].includes(e.key))return;
 scene.selectedIndex=(scene.selectedIndex+(e.key==='ArrowRight'?1:-1)+cases.length)%cases.length;selectScene()
});selectScene();
</script></html>"""


if __name__ == "__main__":
    render(*(Path(p).resolve() for p in sys.argv[1:]))
