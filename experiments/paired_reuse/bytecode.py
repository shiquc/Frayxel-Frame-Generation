from pathlib import Path
import sys,ctypes as ct,re,hashlib,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import SDK,D
def blobs(work):
    text=(work/'Release/embedded_shaders.h').read_text()
    r={k:bytes(map(int,raw.strip(' ,\n').split(','))) for k,raw in re.findall(r'const(?:expr)? unsigned char (\w+)\[\] = \{(.*?)\};',text,re.S) if k not in ('standardSource','performanceSource')}
    assert 'standard8' in r
    for p in (work/'experiments/native_sdr/shaders').iterdir():
        if p.suffix in ('.dxil','.spv'):r[p.name]=p.read_bytes()
    return r
def asm(data):
    d=ct.WinDLL('d3dcompiler_47')
    blob=ct.c_void_p()
    assert d.D3DDisassemble(data,len(data),0,None,ct.byref(blob))==0
    table=ct.cast(blob,ct.POINTER(ct.POINTER(ct.c_void_p)))[0]
    get=ct.WINFUNCTYPE(ct.c_void_p,ct.c_void_p)
    text=ct.string_at(get(table[3])(blob)).decode('ascii')
    ct.WINFUNCTYPE(ct.c_ulong,ct.c_void_p)(table[2])(blob)
    return text
def compare(version):
    a,b=blobs(SDK.parent),blobs(D/version)
    assert a.keys()==b.keys()
    with (D/(version+'_bytecode.csv')).open('w',newline='') as f:
        log=csv.writer(f)
        log.writerow(['shader','base_sha256','test_sha256','equal'])
        for k in sorted(a):
            log.writerow([k,*[hashlib.sha256(c[k]).hexdigest() for c in (a,b)],int(a[k]==b[k])])
    print('total',len(a),'changed',[k for k in a if a[k]!=b[k]])
    for k,v in [('base',a), (version,b)]:
        s=asm(v['standard8'])
        (D/(k+'.asm')).write_text(s)
        print(k, [l for l in s.splitlines() if 'dcl_temps' in l or 'instruction slots' in l])
if __name__=='__main__':compare(sys.argv[1])
