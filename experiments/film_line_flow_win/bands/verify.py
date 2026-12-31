"""Check baseline against the shipping DLL. Compare the lite control to the first study."""
from pathlib import Path
import sys
from zipfile import ZipFile
from io import TextIOWrapper
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test import Bands, D3D11, os, out, csv, np, windows
from bench import root


def validate(card):
    parent=Path(__file__).resolve().parents[1]
    with ZipFile(parent/'records.zip') as archive:
        for key in ('lines','hold','overlay','real','six','transfer'):
            name=f'{key}-{card}.csv'
            if name not in archive.namelist() or not (out/name).is_file():
                continue
            with archive.open(name) as stream:
                ref={(r['name'],r['mode']):r for r in csv.DictReader(TextIOWrapper(stream))
                     if r['mode'] in ('0','8')}
            with (out/name).open() as f:
                matched=0
                for row in csv.DictReader(f):
                    if row['mode'] in ('0','8'):
                        prev=ref[row['name'],row['mode']]
                        for a,b in [('mae','all'),('region','region')]:
                            if prev[a] and abs(float(prev[a])-float(row[b]))>1e-8:
                                raise ValueError((key,row['name'],row['mode'],prev[a],row[b]))
                        matched+=1
                assert matched==len(ref)
                print(name,matched,'matched')
    with ZipFile(root/'packages/windows/Frayxel-SDK-0.9.1-D3D11-win64.zip') as z:
        binary=z.read('bin/x64/frayxel_gpu.dll')
    dll=out/'official.dll'
    dll.write_bytes(binary)
    with Bands(card) as p:
        os.environ['FRAYXEL_DLL']=str(dll)
        with D3D11(card) as official:
            count=0
            for suite in ('angles','real','six','transfer'):
                for i,(name,x,_) in enumerate(windows(suite)):
                    if i%12:
                        continue
                    n=len(x)-1
                    p.mode(x[0],128)
                    p.interpolate_batch(x[0],x[-1],n)
                    p.mode(x[0],0)
                    if not np.array_equal(p.interpolate_batch(x[0],x[-1],n),
                                          official.interpolate_batch(x[0],x[-1],n)):
                        raise ValueError((suite,name))
                    count+=n-1
            print(count,'frames identical to SDK')


if __name__=='__main__':
    validate(int(sys.argv[1]))
