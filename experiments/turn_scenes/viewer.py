"""Standalone local comparison of original GPU readbacks. No sharpening or retouching."""
from experiments.turn_scenes.scan import *
import base64,json

NAMES={'v10035':'无畏契约 · 室内屏幕','p131371':'绝地求生 · 房屋与烟雾','p171636':'绝地求生 · 山崖',
       's207921':'只狼','mcp':'我的世界 · 建筑','mcl':'我的世界 · 林地','c209793':'赛博朋克 2077',
       'w184403':'燕云十六声','jin':'鸣潮','f126878':'极限竞速地平线 5'}

def build(out):
    boxes=read(out/'boxes.csv')
    data={f"{r['clip']}-{r['center']}-{r['n']}-{r['slot']}":r for r in read(out/'pairs.csv') if r['card']=='1'}
    order='v10035-114-4-1 v10035-114-4-2 v10035-114-4-3 v10035-114-2-1 p131371-1210-4-1 p131371-1210-4-2 p131371-1210-4-3 mcl-1160-2-1 mcp-2296-4-2 jin-14272-4-2 f126878-294-2-1 p171636-826-4-3 s207921-130-4-1 c209793-932-4-2 w184403-404-4-1'.split()
    def url(b,fmt='png'):return 'data:image/'+fmt+';base64,'+base64.b64encode(b).decode()
    images=[]
    for tag in order:
        row=data[tag]
        entry=next(b for b in boxes if b['tag']==tag)
        c,i,n,j=tag.split('-')
        diff=round(100*(int(row['flat'])/max(1,int(row['base']))-1),3)
        parts=np.hsplit(cv.imread(str(out/'crops'/(tag+'.png'))),3)
        assert all(x.shape==(152,240,3) for x in parts)
        images.append(dict(label=NAMES[c]+'  /  '+n+'×  /  第 '+str(int(i)-int(n)//2+int(j))+' 帧',
            delta=diff,loc=[entry['x'],entry['y']],still=int(row['diff'])==0,
            src=[url(cv.imencode('.png',x)[1]) for x in parts],
            context=url((out/'crops'/(tag+'-view.jpg')).read_bytes(),'jpeg')))
    html=Path(__file__).with_name('viewer.html').read_text(encoding='utf-8-sig')
    (out/'compare.html').write_text(html.replace('/*IMAGES*/',json.dumps(images,ensure_ascii=False)),encoding='utf8')

if __name__=='__main__':build(Path(sys.argv[1]))
