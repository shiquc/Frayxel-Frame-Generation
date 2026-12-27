"""Test three disjoint portions of suspect recordings, also isolate UNORM8 conversion."""
from experiments.texture_check.run import *
from experiments.texture_pack import probe

def follow(work,ids):
    original=probe.code
    def source(name):
        if name!='plain':return original(name)
        return edit(original('half4'),'cost += (max(size.x,size.y)>400 ? 0.91 : 1.75)*abs(a.zw-b.wz);','cost += 0.0;')
    src=freeze(work,[.125,.5,.875],ids)
    assert len(src)==len(ids)
    with patch.object(probe,'code',source),patch.dict(probe.FMT,plain=8):
        for card in [1,0]:
            out=work/str(card)
            out.mkdir()
            for name in ['base','probe']:
                for ext in ['dll','hlsl']:
                    (out/(name+'.'+ext)).hardlink_to(TMP/'frayxel-pack084'/(name+'.'+ext))
            with devices(out,card,['base','half4','plain','u8']) as g:
                run(out,src,{card:g})
if __name__=='__main__':follow(Path(sys.argv[1]),sys.argv[2:])
