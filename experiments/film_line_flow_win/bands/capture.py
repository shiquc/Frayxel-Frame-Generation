"""Export unmodified RGB frames for local comparison. Run once per tier."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test import Bands, windows, assets, out, balanced, performance, cv2, np
from compare_tiers import read

if performance:
    raise ValueError('Use standard or balanced')
tier='balanced' if balanced else 'standard'
target=assets/'gallery'
target.mkdir(exist_ok=True)
samples=[
    ('overlay','20_8_7.5_0_adapt-c169637_1009','窄栏杆','游戏背景叠加竖栏，覆盖高度 20%'),
    ('overlay','85_8_7.5_0_adapt-c169637_1009','明显改善','同一背景，竖栏覆盖高度 85%'),
    ('fresh','30_9_-14.25_1_showcase-9_1202','局部退步','游戏背景叠加横栏，覆盖宽度 30%'),
    ('real','turn-w184403_1316','游戏原片','原始游戏转镜，未添加栏杆'),
]
refs=read(out)
info=[]
with Bands(1) as p:
    for i,(suite,name,label,detail) in enumerate(samples):
        _,seq,_=next(row for row in windows(suite) if row[0]==name)
        gt=seq[1]
        _,_,before,after=next(item for item in refs[suite] if item[1]==name)
        rgb=[]
        errs=[]
        scores=[]
        for mode,row in [(0,before),(128,after)]:
            p.mode(seq[0],mode)
            frame=p.interpolate_batch(seq[0],seq[2],2)[0]
            rgb.append(frame)
            diff=cv2.absdiff(frame,gt)
            errs.append(diff.mean(2,dtype='float32'))
            scores.append(float(diff.mean()))
            if abs(scores[-1]-float(row['all']))>1e-7:
                raise ValueError((name,mode,'Does not match A/B record'))
        if bool(int(after['changed']))==np.array_equal(*rgb):
            raise ValueError('Changed flag mismatch')
        # Prefer the largest signed local gain/loss in a 200 x 120 crop.
        h,w=gt.shape[:2]
        delta=errs[1]-errs[0]
        if scores[0]>scores[1]:
            delta=-delta
        if scores[0]==scores[1]:
            x,y=w//2,h//2
        else:
            score=cv2.boxFilter(delta,-1,(200,120))
            y,x=np.unravel_index(score[60:h-60,100:w-100].argmax(),(h-120,w-200))
            x,y=int(x+100),int(y+60)
        files=[]
        for j,frame in enumerate(rgb+[gt]):
            path=target/(f'{tier}-{i}-{j}.png' if j<2 else f'ref-{i}.png')
            if not cv2.imwrite(str(path),cv2.cvtColor(frame,cv2.COLOR_RGB2BGR)):
                raise IOError(path)
            if not np.array_equal(cv2.imread(str(path))[:,:,::-1],frame):
                raise ValueError('PNG mismatch')
            files.append(path.name)
        info.append(dict(name=name,label=label,detail=detail,files=files,x=x,y=y,scores=scores))
        print(name,x,y,scores)
(target/(tier+'.js')).write_text('window.'+tier+'='+json.dumps(info,ensure_ascii=False),encoding='utf8')
(target/'index.html').write_bytes(Path(__file__).with_name('gallery.html').read_bytes())
