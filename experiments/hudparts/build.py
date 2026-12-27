"""Compile the pinned contribution and isolated SDR dispatch variants outside the checkout."""
from pathlib import Path
import subprocess as sp
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REV = 'b8dff4d98e269df70fbab94312fe08af02fc7e0d'


def edit(s, a, b):
    if s.count(a) != 1:
        raise ValueError(a)
    return s.replace(a, b)


def parts(s, a, b):
    i = s.index(a)
    return s[i:s.index(b, i)]


def shader(s, mode):
    if mode in ('lite','icon','trim','badge'):
        s = shader(s,'direct')
        code = (HERE/'lite.hlsl').read_text()
        if mode in ('trim','badge'):
            code = '#define SOFT_GATE 1\n'+code
        if mode in ('icon','badge'):
            code += '\n'+(HERE/'icon.hlsl').read_text()
            s = edit(s,'center - 96','center - 72')
            s = edit(s,'center + 96','center + 72')
            s = edit(s,'componentCoarseB < 2)', 'componentCoarseB < 2 || max(componentCoarseA,componentCoarseB)>56)')
            s = edit(s,'int2 shape = last - first + 1;', 'int2 shape = (last - first + 2)/2;')
            s = edit(s,'q = first + int2(i % shape.x','q = first + 2*int2(i % shape.x')
            if mode=='badge':
                s = edit(s,'if (c < best) {','if (c < best || (c == best && k == 4)) {')
        return edit(s,parts(s,'    [branch] if (a.f1.z < 0.12','\n#endif'),code)
    if mode in ('nostate', 'nocomp', 'nosearch', 'track'):
        if mode in ('nostate','track'):
            s = edit(s, parts(s,'    float4 eventRegion =','    uint cw, ch;'), '')
        if mode in ('nocomp','track'):
            s = edit(s, parts(s,'    uint cw, ch;\n    hudMotion.', '    nextVectors[id] = best;'), '')
        if mode == 'nosearch':
            s = edit(s, parts(s,'    uint w, h;\n    vectors.GetDimensions(w, h);\n    if (any(id >= uint2(w, h)))',
                              '    bool reverse = id.x'), '''
    uint w = 2 * ((size.x + 11) / 12), h = (size.y + 11) / 12;
    if (any(id >= uint2(w,h))) return;
    int halfWidth = int(w)/2, start = int(id.x)>=halfWidth ? halfWidth : 0;
    float4 best = 0;
''')
    if mode == 'noedge':
        s = edit(s, '} float hudFixedEdge(float2 p) {', '} float hudFixedEdge(float2 p) { return 0;')
    if mode in ('nodonor','track','direct'):
        s = edit(s, parts(s,'        float a0 = length(a.samplePos','        rgb = lerp(rgb, raw, fixedInk);'), '')
    if mode in ('direct','track'):
        s = edit(s, parts(s,'    // Selection is a discrete UI','\n    }\n#endif') + '\n    }', '')
        s = edit(s, parts(s,'    float moved = max(length(a.samplePos','    rgb = lerp(rgb, target, keep);'), '''
    [branch] if (a.f1.z < 0.12 && difference(rgb,raw) > 0.025 &&
                 max(length(a.samplePos-id),length(b.samplePos-id)) > 1)
        rgb = lerp(rgb, raw, hudEdge(float2(id)));
''')
        if mode == 'direct':
            s = edit(s, parts(s,'    float4 vA = hudTileAt','    [branch] if (a.f1.z < 0.12'), '')
            s = edit(s, '    rgb = lerp(rgb, target, keep);','')
    return s


def build(work, dxc, fusion_variants=None):
    if ROOT in (work, *work.parents):
        raise ValueError('External directory required')
    work.mkdir(parents=True, exist_ok=True)
    src = work/'src'
    sp.run(['git','archive','--format=zip','-o',work/'input.zip',REV,'CMakeLists.txt','frayxel',
            'experiments/native_sdr','tests','samples','native','cmake','LICENSE'], cwd=ROOT,check=True)
    with zipfile.ZipFile(work/'input.zip') as f:
        f.extractall(src)
    graph = src/'native/dispatch_graph.h'
    g = graph.read_text(encoding='utf8')
    original = (src/'frayxel/midpoint.hlsl').read_text(encoding='utf8')
    kernel = src/'experiments/native_sdr/CMakeLists.txt'
    embed = src/'native/embed_kernels.cmake'
    g = edit(g, 'namespace sdr {','''namespace sdr {
inline std::string trial;
extern "C" __declspec(dllexport) void selectTrial(const char *s) { trial = s; }''')
    block = parts(g,'            constexpr U stateTile','            hud = support;')+'            hud = support;'
    state = parts(block,'            constexpr U stateTile','            hud = U(images.size());')
    motion = parts(block,'            hud = U(images.size());','            constexpr U componentTile')
    comp = parts(block,'            constexpr U componentTile','            U spread =')
    spread = parts(block,'            U spread =','            U support =')
    edge = block[block.index('            U support ='):]
    knobs, names, branches, dispatch = [], [], [], []
    modes = ('nostate','nocomp','nosearch','nodonor','noedge','direct','track','lite','icon','trim','badge')
    for mode in (modes if fusion_variants is None else fusion_variants):
        source = shader(original, mode) if fusion_variants is None else fusion_variants[mode](original)
        (src/'frayxel'/(mode+'.hlsl')).write_bytes(source.encode())
        knobs.append('set(source "${PROJECT_SOURCE_DIR}/frayxel/'+mode+'.hlsl")')
        def add(label, entry, flags=''):
            name = mode+'_'+label
            names.append(name)
            knobs.append(f'kernel({name} {entry} -DFX_PAIR_HUD=1 {flags})')
            return '"'+name+'"'
        if fusion_variants is not None or mode in ('nodonor','noedge','direct','track','lite','icon','trim','badge'):
            for kind, flags in [('flow',''), ('single','-DFX_TIMED=1'),
                                ('paired','-DFX_TIMED=1 -DFX_TIMED_PAIR=1')]:
                tag = add(kind,'compose' if kind=='flow' else 'composeAt','-DFX_FLOW_ONLY=1 -Gis '+flags)
                dispatch.append(f'if (trial=="{mode}" && !std::strcmp(name,"{kind}")) return {tag};')
                if kind != 'flow':
                    phase = add('phase_'+kind,'composeAt',
                                '-DFX_FLOW_ONLY=1 -Gis -DFX_CUSTOM_PHASES=1 '+flags)
                    dispatch.append(f'if (trial=="{mode}" && !std::strcmp(name,"phase_{kind}")) return {phase};')
        steps = block
        if mode in ('nostate','nocomp','nosearch','track'):
            steps = edit(steps,'"hud_spread"',add('spread','hudSpread'))
            if mode in ('nostate','track'):
                steps = edit(steps, state, '            U stateRegion = 0;\n')
            if mode in ('nocomp','track'):
                steps = edit(steps, comp, '            U components = 0;\n')
            if mode == 'nosearch':
                steps = edit(steps, motion, parts(motion,'            constexpr U hudTile','            images.push_back')+
                             '            Settings hs{w,h,0,0};\n')
        if mode in ('noedge','track'):
            steps = edit(steps,edge,'            hud = spread;')
        if mode in ('icon','badge'):
            steps = '            Settings hs{w,h,0,0};\n'+edit(comp,
                'v.color ? "hud_components_hdr" : "hud_components"',add('shape','hudComponents'))+'            hud = components;'
        if fusion_variants is not None or mode in ('direct','lite','trim'):
            steps = ''
        if steps != block:
            branches.append(f'if (trial=="{mode}") {{\n{steps}\n}} else ')
    g = edit(g,block,''.join(branches)+'{\n'+block+'\n}')
    g = edit(g,'            if (!std::strcmp(name, "cut"))','\n'.join(dispatch)+'\n            if (!std::strcmp(name, "cut"))')
    # The experimental graph omits the full HUD resources. Never bind the
    # unmodified half-resolution or HDR fusion shaders to that layout.
    g = edit(g,'        build(variants);','''        if (additionalHud && trial!="full" &&
            (variants.half || variants.color || variants.performance))
            throw std::invalid_argument("Unsupported HUD experiment configuration");
        build(variants);''')
    graph.write_bytes(g.encode())
    kernel.write_bytes(edit(kernel.read_text(),'add_custom_target(native_kernels', '\n'.join(knobs)+
                            '\nadd_custom_target(native_kernels').encode())
    embed.write_bytes(edit(embed.read_text(),'foreach(name IN LISTS names)',
                         'list(APPEND names '+' '.join(names)+')\nforeach(name IN LISTS names)').encode())
    tests = (src/'tests/realtime_native.cpp').read_text(encoding='utf8').split('int main(')[0]
    tests = edit(tests, '    bool timed = false;', '    bool timed = false;\n    double times[2]{};')
    tests = edit(tests,'        return batch;', '        this->times[0]=t.flowMs; this->times[1]=t.fusionMs; return batch;')
    (src/'tests/parts.cpp').write_bytes((tests+(HERE/'driver.cpp').read_text()).encode())
    review = (HERE/'review.cpp').read_text()
    if fusion_variants is not None:
        review = edit(review, '"trim","lite"', ','.join('"'+name+'"' for name in fusion_variants))
    (src/'tests/parts_review.cpp').write_bytes((tests+review).encode())
    with (src/'CMakeLists.txt').open('a') as f:
        f.write('''
add_library(parts SHARED tests/parts.cpp)
target_compile_features(parts PRIVATE cxx_std_17)
target_compile_definitions(parts PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(parts PRIVATE frayxel_d3d12 d3d12 dxgi)
add_executable(parts_review tests/parts_review.cpp)
target_compile_features(parts_review PRIVATE cxx_std_17)
target_compile_definitions(parts_review PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(parts_review PRIVATE frayxel_d3d12 d3d12 dxgi)
''')
    sp.run(['cmake','-S',src,'-B',work/'build','-A','x64','-DFRAYXEL_D3D12=ON',
            '-DBUILD_TESTING=OFF','-DFX_DXC='+dxc],check=True)
    sp.run(['cmake','--build',work/'build','--config','Release','--target','parts','parts_review','--parallel','4'],check=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(),sys.argv[2])
