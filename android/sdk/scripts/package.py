from pathlib import Path
import zipfile,hashlib,csv
root=Path(__file__).resolve().parents[1]
out=root/'out'
log=root/'logs'
def sha(b): return hashlib.sha256(b).hexdigest()
paths=sorted(f for f in out.rglob('*') if f.is_file())
names=[f.relative_to(out).as_posix() for f in paths]
for abi,record in [('arm64-v8a','phone-sha.log'),('x86_64','emulator.log')]:
    digest=sha((out/'jniLibs'/abi/'libfrayxel_vk.so').read_bytes())
    if digest!=(log/record).read_text(encoding='utf-8-sig').split()[0].lower():
        raise ValueError('Revalidate the actual installed library: '+abi)
pkg=root/'FrayxelAndroid-0.9.1-local.zip'
with zipfile.ZipFile(pkg,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for key,f in zip(names,paths):z.write(f,'FrayxelAndroid/'+key)
with zipfile.ZipFile(pkg) as z, (log/'delivery.csv').open('w',newline='') as h:
    w=csv.writer(h)
    w.writerow(('relative','bytes','sha256'))
    for key,f in zip(names,paths):
        data=z.read('FrayxelAndroid/'+key)
        if data!=f.read_bytes(): raise ValueError(key)
        w.writerow((key,len(data),sha(data)))
(root/(pkg.name+'.sha256')).write_text(sha(pkg.read_bytes())+'  '+pkg.name+'\n')
print(pkg,len(paths),pkg.stat().st_size)
