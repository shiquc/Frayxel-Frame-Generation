import sys,json
from pathlib import Path
d=json.loads(Path(sys.argv[1]).read_text())['params']
p=Path(sys.argv[2]);s=p.read_text()
def vec(v):return 'float4('+','.join(f'{x:.9e}f' for x in v)+')'
lines=['inline float rank81(Features f){','    float y=0.f;']
for w,b,o in zip(d['0.weight'],d['0.bias'],d['2.weight'][0]):
 a='+'.join('dot(f.'+c+','+vec(w[i*4:i*4+4])+')' for i,c in enumerate('abcde'))
 lines.append(f'    y+={o:.9e}f*max(0.f,{b:.9e}f+{a});')
lines+=['    return y;','}']
# The checked-in shader and its binding manifest use LF on every platform.
source=s.split('// BEGIN WEIGHTS')[0]+'// BEGIN WEIGHTS\n'+'\n'.join(lines)+'\n// END WEIGHTS'+s.split('// END WEIGHTS')[1]
p.write_bytes(source.encode('utf-8'))
