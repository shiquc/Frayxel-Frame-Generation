"""Self-contained comparison page outside the repository, using original measured crops."""
from base64 import b64encode
import csv
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_bank.build import ROOT


def encode(im):
    ok, png = cv2.imencode(".png", im)
    if not ok:
        raise ValueError("encode")
    return "data:image/png;base64," + b64encode(png).decode("ascii")


def render(work):
    if ROOT in (work, *work.parents):
        raise ValueError("Keep images outside the repository")
    data = work/"data"
    scenes = []
    with (data/"crops.csv").open() as f:
        for r in csv.DictReader(f):
            tag = r["outcome"]
            parts = np.hsplit(cv2.imread(str(work/f"{tag}-all.png")),4)
            delta = (int(r["bold_l1"])/int(r["base_l1"])-1)*100
            note = f'事后挑选 · 录像 {r["clip"]} · 第 {r["frame"]} 帧 · {r["n"]}× · 双层积极版相对正式版的局部绝对误差变化 {delta:+.2f}%'
            scenes.append(["局部改善" if tag=="gain" else "局部退步", note, list(map(encode, parts))])
    for label, name, frames in [("战神 · 头部","head",[69,70]),("战神 · 肩甲","shoulder",[69,70]),
                                ("战神 · 斧刃","axe",[69,70]),("怪物猎人世界 · 亮边","border",[189,190,191]),
                                ("WWE · 擂台绳","rope",[273,274,275])]:
        for j in frames:
            ref, base, single, layers, bold = np.hsplit(cv2.imread(str(data/f"hd/{name}-{j}.png")), 5)
            direct = cv2.imread(str(data/f"{name}-{j}-direct.png"))
            parts = [ref, base, direct, bold, single, layers]
            if len({im.shape for im in parts}) != 1:
                raise ValueError(name)
            trio = np.hstack([ref, base, bold])
            if not cv2.imwrite(str(work/f"{name}-{j}-trio.png"), trio):
                raise OSError(name)
            scenes.append([f"{label} · 第 {j} 帧", f"预先固定区域 · {3 if j<100 else 4}×", list(map(encode, parts))])
    (work/"compare.html").write_text(PAGE.replace("DATASET", json.dumps(scenes, ensure_ascii=False)), encoding="utf8")


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frayxel · 分层运动对比</title>
<style>
*{box-sizing:border-box}body{background:#07171e;color:#ebf6fb;font:16px/1.65 "Microsoft YaHei",sans-serif;margin:5vh auto;padding:0 4%;max-width:1600px}
header{font-size:13px;color:#70f3cc;letter-spacing:.13em}h1{font-size:clamp(24px,3vw,36px);margin:.55em 0}
select,button{background:#132c36;color:inherit;font:inherit;border:1px solid #46636e;border-radius:7px;padding:.35em .7em;margin:4px 4px 4px 0}
main{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:1.6em 0}
figure{margin:0;min-width:0}figure:last-child{color:#70f3cc}img{width:100%;outline:1px solid #345158;margin-top:.5em}
p{color:#bdd0d7}body.pixel img{image-rendering:pixelated}
@media(max-width:900px){main{grid-template-columns:repeat(2,1fr)}}
</style>
<header>FRAYXEL / 0.7.5 · D3D11 · T600</header><h1>第二层运动带来了什么变化？</h1>
<select aria-label="场景" id="scene"></select>
<select aria-label="取色策略" id="strength"><option>积极取色</option><option>保守取色</option></select>
<button id="zoom">切换像素显示</button>
<main id="grid"></main><p id="note"></p>
<p>比较右侧两列可单独观察第二层的作用。前两处按改善和退步幅度事后选取，仅提供积极取色。其余区域可切换取色策略。图像随窗口等比例缩放。</p>
<script>
const scenes=DATASET;
const el=id=>document.getElementById(id);
const list=el("scene"),mode=el("strength");
scenes.forEach(([label],i)=>list.add(new Option(label,i)));
function show(){
 const [,note,images]=scenes[list.selectedIndex];
 mode.disabled=images.length===4;
 if(mode.disabled)mode.selectedIndex=0;
 const i=2+2*mode.selectedIndex;
 el("note").textContent=note;
 el("grid").replaceChildren();
 ["录像真实帧","正式版","仅主层","主层 + 第二层"].forEach((label,j)=>{
   const f=document.createElement("figure"),img=new Image();
   img.alt=label;img.src=images[[0,1,i,i+1][j]];
   f.append(label,img);el("grid").append(f)
 })
}
list.onchange=mode.onchange=show;show();
el("zoom").onclick=()=>document.body.classList.toggle("pixel");
</script></html>"""


if __name__ == "__main__":
    render(Path(sys.argv[1]).resolve())
