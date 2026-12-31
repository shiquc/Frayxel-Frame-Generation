"""Generate the Windows probe shaders from the exact Film Line Flow v1 Metal sources."""
from pathlib import Path
import hashlib
import json
import re
import sys

src = Path(__file__).resolve().parent.parent / 'film_line_flow' / 'metal'
out = Path(sys.argv[1])
out.mkdir(exist_ok=True, parents=True)


def metal(name):
    entry = json.loads((src / 'bindings.json').read_text())['cinema_' + name]
    text = (src / entry['source']).read_text(encoding='utf-8')
    if hashlib.sha256(text.encode()).hexdigest() != entry['sha256']:
        raise ValueError('Recheck port for modified input: ' + name)
    return text


def write(name, text):
    text = text.replace('threadgroup_barrier(mem_flags::mem_threadgroup)', 'GroupMemoryBarrierWithGroupSync()')
    text = text.replace('fast::exp', 'exp').replace('mix(', 'lerp(').replace('constexpr float', 'const float')
    text = re.sub(r'\bfloat([234])\(0\)', r'(float\1)0', text)
    # FXC treats some Metal identifiers as keywords or global macros.
    for word in ('small', 'large', 'linear', 'shared', 'point', 'sample'):
        text = re.sub(r'\b' + word + r'\b', 'fl_' + word, text)
    (out / (name + '.hlsl')).write_text(header + text, encoding='utf-8')


header = """
cbuffer Params : register(b0) { uint2 imageSize; uint options; uint unused; }
SamplerState bilinear : register(s0);
Texture2D<float2> luma : register(t2);
Texture2D<float4> vectors : register(t3);
Texture2D<float4> gate : register(t4);
Texture2D<float4> cinemaLines : register(t5);
RWTexture2D<float4> dst : register(u0);
float2 readLuma(float2 p) { return luma.SampleLevel(bilinear,p/float2(imageSize),0); }
"""

# The Windows standard path computes the rest of the pyramid separately.
assert metal('luma').startswith('#define CINEMA_FILTER 4')
(out/'filter.hlsl').write_text("""
cbuffer Params : register(b0) { uint2 imageSize; }
Texture2D<float4> a : register(t0);
Texture2D<float4> b : register(t1);
RWTexture2D<float2> fine : register(u0);
float2 pair(int2 p) {
    p=clamp(p,0,int2(imageSize)-1);
    float3 w=float3(.299,.587,.114);
    return float2(dot(a[p].rgb,w),dot(b[p].rgb,w));
}
[numthreads(8,8,1)]
void main(uint2 p : SV_DispatchThreadID) {
    if (any(p>=imageSize)) return;
    int2 x=int2(p), u=int2(1,0), v=int2(0,1);
    fine[p]=.5*pair(x)+.125*(pair(x-u)+pair(x+u)+pair(x-v)+pair(x+v));
}
""", encoding='utf-8')

gate = metal('gate')
assert gate.startswith('#define CINEMA_GATE 1')
gate = gate[gate.index('    uint2 size='):gate.index('#if CINEMA_GATE == 1')]
gate = gate.replace('uint2(vectors.get_width(),vectors.get_height())','((imageSize+3)/4)')
gate = gate.replace('ushort ', 'uint ').replace('vectors.read(min(p,size-1))','vectors[min(p,size-1)]')
gate = gate.replace('a+=m>25; b+=m>81; c+=m>196;', 'a+=uint(m>25); b+=uint(m>81); c+=uint(m>196);')
write('gate', """
groupshared uint fast5[128],fast9[128],large[128];
[numthreads(128,1,1)]
void main(uint t : SV_GroupIndex) {
""" + gate + """
    if (t==0) {
        float keep=(1-smoothstep(.24,.49,f))*(1-smoothstep(.07,.22,g))*(1-smoothstep(.025,.13,h));
        dst[uint2(0,0)]=float4(keep,f,g,h);
    }
}
""")

profiles = metal('line_profiles')
assert profiles == metal('line_consensus')
const = """
static const uint tilesX=8, tilesY=6, tileCount=48;
static const int span=160, radius=36, shifts=73, support=80, first=40;
"""
prof = profiles[profiles.index('    const uint axis='):profiles.index('kernel void cinemaLineConsensus')]
prof = re.sub(r'    threadgroup .*?;\n', '', prof)
prof = prof.replace('float2(luma.get_width(),luma.get_height())', 'float2(imageSize)')
prof = prof.replace('luma.sample(pixelSmp,','readLuma(')
prof = prof.replace('evidence.write(float4(corr,strength*anisotropy*valid,periodicity,0),uint2(lane,tile));',
                    'dst[uint2(lane,tile)]=float4(corr,strength*anisotropy*valid,periodicity,0);')
prof=prof.replace('lane>=shifts', 'lane>=uint(shifts)')
write('profiles',const + """
groupshared float2 dx[span], grad[span];
[numthreads(160,1,1)]
void main(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint tile=group.x;
""" + prof)
cons = profiles[profiles.index('    if (lane<tileCount)'):]
cons = re.sub(r'evidence\.read\(uint2\(([^)]+)\)\)', r'vectors[uint2(\1)]', cons)
cons = re.sub(r'lines\.write\((.*),uint2\(axis,0\)\);', r'dst[uint2(axis,0)]=\1;', cons)
cons=cons.replace('d<=radius','d<=uint(radius)').replace('lane<shifts','lane<uint(shifts)')
cons=cons.replace('d<shifts-1','d<uint(shifts-1)')
write('consensus', const + """
groupshared float r[shifts], coverage[shifts], period[tileCount];
[numthreads(96,1,1)]
void main(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint axis=group.x;
""" + cons)

s = metal('flow')
assert '#define CINEMA_VERSION 1' in s and '#define CINEMA_LINE 3' in s
s = s[:s.index('#include')] + s[s.index('#define CINEMA_VERSION'):]
s = s.replace('constant float ', 'static const float ')
s = s[:s.index('constexpr sampler')] + s[s.index('inline float2 channel'):]
s = re.sub(r'texture2d<float> (?:l|luma|vectors),\s*', '', s)
s = re.sub(r'\blum\((?:l|luma),', 'readLuma(', s)
s = re.sub(r'\b(solve|cost|lineCorrection)\((?:l|luma),', r'\1(', s)
s = s.replace('estimate(luma,vectors,','estimate(')
s = s.replace('l.read(gid*4)','luma[gid*4]').replace('vectors.sample(bilinear,(p+original)/(wh*4))',
                'vectors.SampleLevel(bilinear,(p+original)/(wh*4),0)')
s = s.replace('vectors.get_width(),vectors.get_height()','(imageSize+3)/4')
s = s.replace('luma.get_width(),luma.get_height()','imageSize')
s = s[:s.index('kernel void')] + """
[numthreads(8,8,1)]
void main(uint2 gid : SV_DispatchThreadID) {
""" + s[s.index('    uint2 maxId='):]
s = s.replace('info.size','imageSize').replace('int2(0)','int2(0,0)')
s = re.sub(r'(\w+)\.read\((uint2\([^)]*\)|\w+)\)', r'\1[\2]', s)
s = re.sub(r'nextVectors.write\((.*),gid\);', r'dst[gid]=\1;', s)
s = s.replace('gate[uint2(0,0)].x', '(options&4) ? gate[uint2(0,0)].x : 0')
s = s.replace('bool lineMatch=max', 'bool lineMatch=(options&2) && max')
s = s.replace('for (uint ', '[unroll] for (uint ')
s = s.replace('if (pairGain>', '[branch] if (pairGain>').replace('if (lineMatch)', '[branch] if (lineMatch)')
# FXC uses legacy for-loop scoping. Give each hidden layer its own scope.
s = s.replace('[unroll] for (uint j=0;j<CINEMA_HIDDEN;j++) {',
              '{ [unroll] for (uint j=0;j<CINEMA_HIDDEN;j++) {')
s = s.replace('[j]=max(0.,v);','[j]=max(0.,v); }')
s = s.replace('[unroll] for (uint i=0;i<CINEMA_INPUT;i++) data[i]=',
              '{ [unroll] for (uint i=0;i<CINEMA_INPUT;i++) data[i]=')
s = s.replace('clamp(data[i],-6.0f,6.0f);','clamp(data[i],-6.0f,6.0f); }')
write('refine',s)

# Experimental non-neural variant. Correct only clear disagreements across slats.
lite=s.replace('#define CINEMA_GATE 1', '#define CINEMA_GATE 0')
lite=lite.replace('float pairGain=1;', 'float pairGain=0;')
lite=lite.replace('bool lineMatch=(options&2) && max', 'bool lineMatch=max')
lite=lite.replace('float2 target=prior+', '''
    float2 result=prior;
    [branch] if (!(abs(shift-dot(prior,n))<1.5f)) {
    float2 target=prior+''')
lite=lite.replace('for (int j=-1;j<=1;++j) for(int i=-2;i<=2;++i)',
                  'const int j=0; [unroll] for(int i=-2;i<=2;++i)')
lite=lite.replace('float anisotropy=', '''
    e0*=3; e1*=3; ea*=3; eb*=3; ab*=3; energy*=3;
    float anisotropy=''')
lite=lite.replace('return mix(prior,target,gain);', 'result=mix(prior,target,gain); } return result;')
write('lite',lite)
