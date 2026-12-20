"""Display the actual 4K 2x midpoint samples for seed 41 in a standalone local page."""
import argparse
from base64 import b64encode
from pathlib import Path

import cv2
import numpy as np

from experiments.hand_motion.check import pose, rgba, scene, silhouette
from frayxel.gpu import D3D11


def page(adapter):
    scale = 2
    bg, skin, mask = scene(scale, 41)
    out = np.empty((1, *bg.shape), np.uint8)
    panels = []
    with D3D11(adapter) as standard, D3D11(adapter, performance=True, half_flow=True) as fast:
        if not standard.embedded_shaders or not fast.embedded_shaders:
            raise RuntimeError("Expected embedded shaders")
        for axis, title in (("x", "向右"), ("y", "向下")):
            for step, (p, q) in enumerate(((-4, -3), (-3, -1), (-1, 2))):
                a = pose(bg, skin, mask, axis, p*48)[0]
                b = pose(bg, skin, mask, axis, q*48)[0]
                ref, x, y = pose(bg, skin, mask, axis, (p+q)*24)
                target = silhouette(ref)
                label = f"{title} {(q-p)*48} px"
                panels.append(f'<input type="radio" name="test" id="{axis}{step}" '
                              f'{"checked" if axis=="x" and step==1 else ""}>'
                              f'<label for="{axis}{step}">{label}</label><section>')
                for name, gpu in (("参考中间帧", None), ("标准版", standard), ("性能版", fast)):
                    if gpu:
                        rgba(gpu, a, b, 2, out)
                    frame = ref if gpu is None else out[0]
                    actual = silhouette(frame)
                    iou = (actual & target).sum() / (actual | target).sum()
                    roi = frame[y+8:y+484, x+118:x+522]
                    ok, png = cv2.imencode(".png", cv2.cvtColor(roi, cv2.COLOR_RGBA2BGR))
                    if not ok:
                        raise RuntimeError("PNG encoding failed")
                    panels.append(f'<figure><figcaption>{name}<b>{iou:.2%}</b></figcaption>'
                                  f'<img alt="{label} {name}" src="data:image/png;base64,'
                                  f'{b64encode(png).decode()}"></figure>')
                panels.append("</section>")
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frayxel · 手指轮廓对照</title>
<style>
body{background:#12181e;color:#eef4f5;font:16px/1.6 system-ui,sans-serif;margin:4vw auto;width:92%;max-width:1250px}
p{color:#bbcad1}h1{font-size:26px;margin:.2em 0}main{display:flex;flex-wrap:wrap;gap:10px}
input{position:absolute;opacity:0}label{padding:7px 12px;border-radius:6px;background:#273640;cursor:pointer}
input:focus-visible+label{outline:2px solid white}input:checked+label{background:#81e3c7;color:#11362b}
section{display:none;order:2;width:100%;gap:14px}input:checked+label+section{display:flex}
figure{margin:0;flex:1;min-width:0}figcaption{margin:12px 0}b{float:right;color:#81e3c7}
img{width:100%;border-radius:6px}@media(max-width:650px){section{flex-direction:column}}
</style><h1>手指轮廓对照 · v0.7.5</h1>
<p>D3D11 · 4K SDR · 2× 插帧 · 合成手形，静止背景。选择相邻原帧的方向和位移，观察指尖、指缝与指根。</p>
<main>""" + "".join(panels) + """</main>
<p>百分比为这一帧完整手形与参考手形的交并比，未平移校正。显示部分为同位置局部裁切。此例未加入运动模糊，不含影视画面。</p></html>"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    args.output.write_text(page(args.adapter), encoding="utf8")
