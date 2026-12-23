"""Export the 12 pre-existing diagnostic crops. All images remain outside Git."""
from base64 import b64encode
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.tiny_choice.cache import ROOT
from experiments.tiny_choice.report import read

LABELS = {"head":"战神 · 头部","shoulder":"战神 · 肩甲","axe":"战神 · 斧刃",
          "border":"怪物猎人世界 · 亮边","rope":"WWE · 擂台绳"}


def render(work):
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    regions = read(work/"regions.csv")
    parts = []
    for r in regions:
        if r["adapter"]!="1" or r["method"]!="context":
            continue
        name = r["region"]
        frame,start,x,y,w,h = [int(r[k]) for k in ("frame","start","x","y","w","h")]
        path = f"{r['clip']}_{start}_{r['n']}"
        with np.load(work/"1"/(path+".npz")) as z:
            i = frame-start
            im = z["frames"][i]
            base = z["base"][i-1]
        ai = np.load(work/"pred"/(path+".npy"),mmap_mode="r")[i-1]
        ref,official,trial = [v[y:y+h,x:x+w] for v in (im,base,ai)]
        old,new = [int(cv2.norm(ref,v,cv2.NORM_L1)) for v in (official,trial)]
        if new!=int(r["l1"]):
            raise ValueError(r)
        img = np.hstack([ref,official,trial])
        file = work/f"{name}-{frame}.png"
        if not cv2.imwrite(str(file),cv2.cvtColor(img,cv2.COLOR_RGB2BGR)):
            raise OSError(file)
        data = b64encode(file.read_bytes()).decode("ascii")
        label = LABELS[name]
        change = 100*(new/old-1)
        parts.append(f"""<section><h2>{label} · 第 {frame} 帧</h2>
          <p>区域绝对误差变化 {change:+.2f}%</p>
          <div><span>真实帧</span><span>正式版</span><span>微型选择器</span></div>
          <img alt="{label}第 {frame} 帧" src="data:image/png;base64,{data}"></section>""")
    if len(parts)!=12:
        raise ValueError(len(parts))
    (work/"compare.html").write_text(HEAD+"".join(parts)+"</html>",encoding="utf8")


HEAD = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Frayxel · 微型选择器对照</title><style>
body{background:#07161c;color:#ecf1f8;font:16px/1.6 "Microsoft YaHei",sans-serif;
margin:auto;padding:3vw;max-width:1160px}
section{padding:1.5em 0;border-top:1px solid #3a525a}h1,h2{margin:0}h2{font-size:20px}
p{color:#bdd0d7}div{display:flex}span{flex:1;text-align:center;color:#75efda}
img{width:100%;margin-top:8px}input:checked~section img{image-rendering:pixelated}
</style><h1>运动轮廓 · 12 个固定区域</h1>
<p>1080p · T600 · 录像真实帧与两种插帧结果。负数表示局部误差下降，仍可能伴随纹理损失。</p>
<input id="pixel" type="checkbox"><label for="pixel">放大时显示原始像素边界</label>"""


if __name__=="__main__":
    render(Path(sys.argv[1]).resolve())
