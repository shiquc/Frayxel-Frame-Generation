"""Offline visual index. Keep extracted frames beside the local evaluation clips."""
from pathlib import Path
import sys

CASES = [
    ('5-220-2','马力欧卡丁车 · 跳台','两卡都触发切镜保护。第三列直接重复第一列，赛道标线停在原位。'),
    ('6-60-2','英灵神殿 · 闪光','两卡都触发切镜保护。第二列树木已经亮起，第三列仍保持原先的暗画面。'),
    ('network-selection-316-1','异星工厂 · 切换物流界面','右侧物品栏突然消失，生成帧的数字和图标混在了一起。'),
    ('12-560-2','梦幻花园 · 头像入场','左边界出现半张脸，眼睛和嘴被背景拉开。'),
    ('10-412-1','死亡回归 · 角色发光','参考帧中的角色已发出蓝光，生成帧里轮廓几乎消失。'),
    ('20-260-3','地铁跑酷 · 角色翻转','角色变透明，身后留有残影，左侧车身边缘破碎。'),
    ('11-124-1','使命召唤手游 · 转镜','树木、角色和文字附近出现拖影。'),
    ('5-164-2','马力欧卡丁车 · 终点','近处黑白棋盘纹理变成大片色块。'),
    ('command-and-conquer-36-1','命令与征服 · 镜头启动','录像中镜头先停再动，生成帧提前移动了地图。'),
    ('faster-rockets-704-2','异星工厂 · 传送带','密集重复纹理对照，留意蓝色传送带上的物品。'),
    ('red-alert-12-2','红色警戒 · 坦克','参考帧的亮线在生成帧中缺失。'),
]


def write(folder):
    page = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frayxel · 画面异常复查</title><style>
body{margin:0 auto;padding:24px;max-width:1060px;background:#10161e;color:#e7eff7;font:16px/1.6 system-ui}
h1{font-size:26px}h2{font-size:20px;margin-bottom:2px}small,p{color:#acbfd3;margin:4px 0 14px}
section{padding:16px 0 28px;border-top:1px solid #344151}img{width:100%;display:block}
header{display:grid;grid-template-columns:repeat(4,1fr);text-align:center;background:#243143;padding:8px 0;font-size:clamp(10px,2vw,15px)}b{color:#80e3c3}
</style><h1>Frayxel v0.7.5 · 画面异常复查</h1>
<p>T600 · D3D11 标准档 · 4×　上排为全图缩略，下排为同一位置的局部原尺寸像素。点击图片查看大图。压缩录像只作参考，样本按异常筛选。</p>"""
    for key,title,desc in CASES:
        name,start,slot = key.rsplit('-',2)
        a,i = int(start),int(slot)
        assert (folder/(key+'.png')).exists()
        page += f"""<section><h2>{title}</h2><small>起始帧 {a} · 第 {i} 张插帧</small><p>{desc}</p>
<header><span>输入 {a}</span><b>录像 {a+i}</b><b>生成 {a+i}</b><span>输入 {a+4}</span></header>
<a href="{key}.png"><img loading="lazy" src="{key}.png" alt="{title}"></a></section>"""
    (folder/'index.html').write_text(page+'</html>', encoding='utf8')


if __name__=='__main__':
    write(Path(sys.argv[1]))
