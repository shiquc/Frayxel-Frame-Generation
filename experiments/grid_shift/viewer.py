"""Package the raw diagnostic strips for aligned inspection."""
from experiments.grid_shift.run import *
from experiments.grid_shift.report import load
from experiments.turn_scenes.viewer import NAMES
import json,base64

def make(out):
    def uri(b,fmt='png'):
        return 'data:image/'+fmt+';base64,'+base64.b64encode(b).decode()
    items=[]
    details=load(out/'detail','info')
    wide=load(out,'crops')
    assert len(details)==len(wide)==58
    for rows,folder,wh in [(details,'detail','128×80'),(wide,'crops','240×144')]:
        for r in rows:
            c=r['clip']
            tag=c+'-'+r['center']
            src=out/folder/tag
            rgb=cv.imread(str(src)+'.png')
            a,b,d=np.hsplit(rgb,3)
            assert str(a.shape[1])+'×'+str(a.shape[0])==wh
            x,y=(r['orig'],r['shift']) if folder=='detail' else (r['orig_mae'],r['shift_mae'])
            label=f"{NAMES[c]}　/　第 {r['center']} 帧　/　{wh}"
            items.append(dict(label=label,loc=[r['x'],r['y']],value=f"局部 RGB 平均绝对误差　原位 {x}　右移 {y}",
                  src=[uri(cv.imencode('.png',im)[1]) for im in (a,b,d)],
                  context=uri(Path(str(src)+'.jpg').read_bytes(),'jpeg')))
    html=(ROOT/'experiments/turn_scenes/viewer.html').read_text(encoding='utf-8-sig')
    def section(start,end,s):
        nonlocal html
        i=html.index(start)
        j=html.index(end,i)
        html=html[:i]+s+html[j:]
    section('黄框标出取样位置。','</p></section>', '黄框内为同一位置，两列均为 v0.8.4。将两张输入一起右移 1 像素，生成后移回对齐。误差相对真实帧计算，越低越好。')
    section('从 800 张','<br>', '58 张非切镜 2× 中点，各展示两种裁剪。小图挑选局部误差变化大的区域，大图挑选输出差异大的区域。以下差异不代表整体改善。')
    section("p.still?",";$('pos')","p.value")
    for old,new in [('同位置画面对照','网格平移诊断'),('原版 v0.8.4','原位插帧'),('实验版 flat','右移 1 像素后复位'),('原版','原位插帧'),('实验版','移回复位'),('/*IMAGES*/',json.dumps(items,ensure_ascii=False))]:
        html=html.replace(old,new)
    (out/'compare.html').write_text(html,encoding='utf8')
    for name in ('mcp-2296','jin-14160','v10035-122','w184403-854'):
        src=out/'detail'/name
        a,b,d=np.hsplit(cv.imread(str(src)+'.png'),3)
        # Diagnostic color key, based on the maximum channel difference.
        m=cv.absdiff(b,d).max(axis=2)
        chart=np.full(a.shape,(37,27,20),np.uint8)
        chart[m>8]=(193,195,61)
        chart[m>32]=(92,170,255)
        assert cv.imwrite(str(src)+'-map.png',np.hstack([a,b,d,chart]))

if __name__=='__main__':make(Path(sys.argv[1]))
