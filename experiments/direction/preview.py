"""Create a local-only view of the shared input and two held-out frames."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from experiments.direction.evaluate import clips, flow_grid
from experiments.direction.validate import devices
from experiments.visibility.preview import png


def preview(folder, root):
    page = (Path(__file__).parents[1] / "visibility/preview.html").read_text(encoding="utf8")
    samples, cells = [], {}
    with devices(folder, 1, [3, 13, 23]) as gpus:
        for tag, _, frames in clips(root, [3], 1920, "screen"):
            pred = {"reference": frames[1:-1]}
            for mode, gpu in gpus.items():
                name = "m"+str(mode)
                pred[name] = gpu.interpolate_batch(frames[0], frames[-1], 3)
                if tag == "gow/68":
                    vx = flow_grid(gpu, frames[0].shape, 0)[..., 0]
                    y, x = (np.indices(vx.shape) + 0.5) * 4
                    roi = np.maximum(abs(x-209*2.4), abs(y-134*2.4)) <= 12*2.4
                    y0, x0 = np.min(np.argwhere(roi), axis=0) * 4
                    cells[name] = vx[roi].reshape(15, 15).tolist()
            if tag == "gow/68":
                crop = png(frames[0][y0-42:y0+102, x0-98:x0+158])
                regions = [("战神 · 头部与肩甲", 260, 180), ("战神 · 右手与地面", 480, 550)]
            else:
                def error(key):
                    return sum(cv2.absdiff(a, b).astype(np.float32).sum(axis=2)
                               for a, b in zip(pred[key], pred["reference"]))
                diff = cv2.boxFilter(error("m3") - error("m0"), -1, (512, 288))
                _, _, better, worse = cv2.minMaxLoc(diff[144:-143, 256:-255])
                regions = [("蜘蛛侠 · 局部误差下降", *better), ("蜘蛛侠 · 局部误差上升", *worse)]
            for title, u, v in regions:
                for i in range(2):
                    frame = int(tag.split("/")[1]) + i + 1
                    samples.append(dict(title=f"{title} · 第 {frame} 帧",
                                        images={k: png(data[i][v:v+288, u:u+512]) for k, data in pred.items()}))
            if tag == "spider/36":
                break
    page = page.replace("转镜取色对比", "局部运动方向").replace("快速转镜时的人物轮廓", "运动方向 · 原帧与生成帧")
    page = page.replace("取自《战神》第 68 和 71 帧之间。", "战神使用固定区域，蜘蛛侠展示 4 像素方案局部误差降幅和增幅最大的窗口。")
    page = page.replace('base:"默认版",fit:"轨迹修正 · fit",guard:"保留相近色 · guard"',
                        'm0:"v0.7.3",m3:"4 像素",m13:"8 像素",m23:"16 像素"')
    page = page.replace('value="guard"', 'value="m3"')
    panel = '''<h2>战神 · 第 68 帧的前向运动</h2>
<p>白框对应头部附近 15 × 15 个网格。红色标记向右超过 96 像素的位置，仅用于定位，不能断定全部为错误运动。</p>
<label>选择方案<select id="layer"></select></label>
<div style="position:relative;aspect-ratio:16/9;margin-top:12px"><img src="CROP" alt="战神第 68 帧">
<svg id="overlay" viewBox="0 0 256 144" style="position:absolute;inset:0;width:100%"></svg></div>
<p id="count"></p><h2>生成帧对照</h2>'''.replace("CROP", crop)
    page = page.replace("<nav>", panel + "<nav>")
    script = '''const grid=GRID;
for(const k of Object.keys(grid)) el("layer").add(new Option(names[k],k));
function drawGrid(){
 const g=grid[el("layer").value];let n=0;
 let html='<rect x="98" y="42" width="60" height="60" stroke="white" stroke-width=".4" fill="none"/>';
 g.forEach((row,y)=>row.forEach((v,x)=>{
   if(v>96)n++;
   html+='<rect x="'+(98+4*x)+'" y="'+(42+4*y)+'" width="4" height="4" fill="red" fill-opacity="'+(v>96?.55:0)+'" stroke="white" stroke-opacity=".25" stroke-width=".15"><title>水平位移 '+v+' 像素</title></rect>';
 }));
 el("overlay").innerHTML=html;el("count").textContent=n+" / 225 个网格向右超过 96 像素。悬停查看水平位移。";
}
el("layer").onchange=drawGrid;drawGrid();'''.replace("GRID", json.dumps(cells))
    if '/*SAMPLES*/[]' not in page or 'm3:' not in page or len(samples) != 8:
        raise ValueError("Missing crops or unexpected template")
    page = page.replace('/*SAMPLES*/[]', json.dumps(samples)).replace("</script>", script + "\n</script>")
    (folder / "comparison.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    args = parser.parse_args()
    preview(args.folder, args.clips)
