"""Package a clean CMake install tree, including Linux modes and relative symlinks."""
import argparse
import gzip
import hashlib
import io
import re
import tarfile
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(stage, dest, shaders):
    library, = (stage / 'lib').glob('libfrayxel_vk.so.0.*.*')
    version = library.name.split('.so.')[1]
    if not re.fullmatch(r'0\.\d+\.\d+', version):
        raise ValueError('Unexpected SONAME version')
    prefix = 'Frayxel-Linux-x86_64'
    dest.mkdir(parents=True, exist_ok=True)
    output = dest / f'Frayxel-SDK-{version}-Vulkan-linux-x86_64-dev.tar.gz'
    programs = ['bin/fx_abi', 'bin/fx_pair', 'bin/fx_realtime']
    soname = 'lib/' + library.name
    paths = programs + [soname, 'README.md', 'LICENSE', 'check.sh', 'preview.py', 'rails.py',
                        'FrayxelLinux.cmake', 'sample/CMakeLists.txt', 'sample/main.cpp',
                        'sample/host.h', 'sample/host_vk.h']
    paths.extend('include/' + name + '.h' for name in
                 ('frayxel', 'frayxel_rt', 'frayxel_vk', 'frayxel_rt_vk'))
    data = {name: (stage / name).read_bytes() for name in sorted(paths)}
    for name in programs + [soname]:
        image = data[name]
        if image[:6] != b'\x7fELF\x02\x01' or image[18:20] != b'\x3e\x00':
            raise ValueError(f'{name} is not an x86_64 Linux ELF')
        if b'libfrayxel_vk.so.0\0' not in image:
            raise ValueError(f'Missing SDK SONAME in {name}')
        if name in programs and b'$ORIGIN/../lib\0' not in image:
            raise ValueError(f'Missing relative library path in {name}')
    for name in data:
        if name not in programs and name != soname:
            data[name] = data[name].replace(b'\r\n', b'\n')
    # Cross builds on Windows can produce regular files in place of symlinks.
    links = {'lib/libfrayxel_vk.so.0': library.name, 'lib/libfrayxel_vk.so': 'libfrayxel_vk.so.0'}
    write_archive(output, prefix, data, programs + ['check.sh'], links)
    if shaders:
        source_archive(dest, version, shaders)


def source_archive(dest, version, shaders):
    root = Path(__file__).resolve().parents[2]
    paths = ['LICENSE', 'frayxel/line_flow.hlsl', 'frayxel/midpoint.hlsl', 'tests/hdr_motion.h',
             'native/linux/sample/CMakeLists.txt',
             'native/flow_refinement.h', 'native/refinement.cmake', 'native/embed_kernels.cmake']
    paths.extend(f.relative_to(root).as_posix() for f in (root/'frayxel/ranked_flow').glob('*.hlsl'))
    for folder, patterns in {
            'linux': ('*.cmake', '*.py', '*.md', 'CMakeLists.txt', 'check.sh', 'version.cpp'),
            'android/core': ('*.h', '*.inl', 'vk.cpp'),
            'android/include': ('*.h',),
            'android/platform': ('*.h', 'exports.map'),
            'android/tests': ('*.h', 'abi.c', 'realtime.cpp'),
            'android/sample': ('*.h', 'main.cpp'),
            'android/shaders': ('*.hlsl', '*.cmake', 'CMakeLists.txt'),
    }.items():
        for pattern in patterns:
            paths.extend(f.relative_to(root).as_posix() for f in (root/'native'/folder).glob(pattern)
                         if f.name != 'shader_variants.h')
    data = {p: (root/p).read_bytes().replace(b'\r\n', b'\n') for p in sorted(paths)}
    header = (shaders/'spv.h').read_bytes()
    if header.count(b'alignas(4) static constexpr unsigned char k_') != 67 or any(
            b'#define FX_' + flag + b' 1\n' not in header for flag in (b'LINE_FLOW', b'RANKED_FLOW', b'HDR_EDGES')):
        raise ValueError('Expected the complete Linux bundle including rail, ranked flow and HDR protections')
    data['prebuilt/spv.h'] = header
    data['README.md'] = data['native/linux/BUILD.md']
    prefix = f'Frayxel-Linux-{version}-source'
    write_archive(dest / (prefix + '.tar.gz'), prefix, data, ['native/linux/check.sh'], {})


def write_archive(output, prefix, data, programs, links):
    data['SHA256SUMS'] = ''.join(f'{digest(value)}  {name}\n' for name, value in data.items()).encode()
    with output.open('wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as archive:
            for name, value in data.items():
                info = tarfile.TarInfo(f'{prefix}/{name}')
                info.mode = 0o755 if name in programs else 0o644
                info.size = len(value)
                archive.addfile(info, io.BytesIO(value))
            for name, target in links.items():
                info = tarfile.TarInfo(f'{prefix}/{name}')
                info.type, info.mode, info.linkname = tarfile.SYMTYPE, 0o777, target
                archive.addfile(info)
    with tarfile.open(output) as archive:
        for name, value in data.items():
            if archive.extractfile(f'{prefix}/{name}').read() != value:
                raise ValueError(f'Archive mismatch for {name}')
        for name, target in links.items():
            path = (Path(name).parent / target).as_posix()
            if archive.extractfile(f'{prefix}/{name}').read() != archive.extractfile(f'{prefix}/{path}').read():
                raise ValueError(f'Broken link for {name}')
    checksum = digest(output.read_bytes())
    output.with_suffix('.gz.sha256').write_bytes(f'{checksum}  {output.name}\n'.encode())
    print(output, checksum)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('stage', type=Path)
    cli.add_argument('destination', type=Path)
    cli.add_argument('--shaders', type=Path, help='Also package sources with spv.h from this directory')
    opts = cli.parse_args()
    package(opts.stage, opts.destination, opts.shaders)
