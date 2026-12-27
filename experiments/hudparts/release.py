"""Use the signed-off 0.8.1 package in its own process, away from the trial DLL."""
import ctypes as ct
import hashlib
import json
from multiprocessing import Pipe, Process, RawArray
from pathlib import Path
import subprocess as sp
import sys
import zipfile

import numpy as np
from experiments.hudparts.build import HERE, ROOT, edit
from experiments.hudparts.run import Runner


def build(out):
    if ROOT in (out, *out.parents):
        raise ValueError('Use a separate directory outside the repo')
    src = out/'source'
    (src/'tests').mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(ROOT/'packages/Frayxel-SDK-0.8.1-D3D12-win64.zip') as package:
        manifest = json.loads(package.read('manifest.json'))
        assert manifest['version']=='0.8.1'
        for name,digest in manifest['sha256'].items():
            if name.startswith(('include/','lib/x64/','bin/x64/','samples/realtime_native/')):
                data = package.read(name)
                if hashlib.sha256(data).hexdigest()!=digest:
                    raise ValueError(name)
                package.extract(name,src)
    def original(name):
        return sp.check_output(['git','show','3a55c08:tests/'+name],cwd=ROOT)
    for name in ('phase_cases.h','hdr_row.h'):
        (src/'tests'/name).write_bytes(original(name))
    tests = original('realtime_native.cpp').decode().split('int main(')[0]
    tests = edit(tests,'    bool timed = false;', '    bool timed = false;\n    double times[2]{};')
    tests = edit(tests,'        return batch;', '        this->times[0]=t.flowMs; this->times[1]=t.fusionMs; return batch;')
    driver = '\n'.join(line for line in (HERE/'driver.cpp').read_text().splitlines()
                       if 'selectTrial(' not in line and 'fxSetEnhancedHudProtectionD3D12' not in line)
    (src/'tests/parts.cpp').write_bytes((tests+driver).encode())
    (src/'CMakeLists.txt').write_text('''cmake_minimum_required(VERSION 3.20)
project(official LANGUAGES CXX)
add_library(parts SHARED tests/parts.cpp)
target_compile_features(parts PRIVATE cxx_std_17)
target_compile_definitions(parts PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_include_directories(parts PRIVATE include)
target_link_libraries(parts PRIVATE "${CMAKE_SOURCE_DIR}/lib/x64/frayxel_d3d12.lib" d3d12 dxgi)
add_custom_command(TARGET parts POST_BUILD COMMAND ${CMAKE_COMMAND} -E copy_if_different
  "${CMAKE_SOURCE_DIR}/bin/x64/frayxel_d3d12.dll" "$<TARGET_FILE_DIR:parts>")
''')
    sp.run(['cmake','-S',src,'-B',out/'build','-A','x64'],check=True)
    sp.run(['cmake','--build',out/'build','--config','Release'],check=True)


def worker(conn,raw,out,card):
    runner = Runner(out,card,['base'])
    try:
        mod = ct.WinDLL('kernel32',use_last_error=True)
        mod.GetModuleHandleW.restype = ct.c_void_p
        dll = mod.GetModuleHandleW('frayxel_d3d12.dll')
        path = ct.create_unicode_buffer(1024)
        assert dll and mod.GetModuleFileNameW(ct.c_void_p(dll),path,len(path))
        assert Path(path.value).samefile(out/'build/Release/frayxel_d3d12.dll')
        digest = hashlib.sha256(Path(path.value).read_bytes()).hexdigest()
        assert digest=='9f1662d03b877ec1f209044f492d76f17bcd29eb41f91a818ca42e0ce49c5552'
        conn.send(digest)
        while True:
            task = conn.recv()
            if task is None:
                break
            h,w,n = task
            images = view(raw,h,w,n)
            images[2:] = runner.render('base',images[0],images[1],n)[0]
            conn.send(True)
    finally:
        runner.close()


def view(raw,h,w,n):
    return np.frombuffer(raw,np.uint8,count=(n+1)*w*h*4).reshape(n+1,h,w,4)


class Official:
    def __init__(self,out,card):
        self.conn,child = Pipe()
        self.raw = RawArray('B',7*1920*1080*4)
        self.process = Process(target=worker,args=(child,self.raw,out,card))
        self.process.start()
        child.close()
        print('Loaded v0.8.1',self.conn.recv(),flush=True)

    def start(self,a,b,n):
        h,w,_ = a.shape
        self.data = view(self.raw,h,w,n)
        self.data[0],self.data[1] = a,b
        self.conn.send((h,w,n))

    def finish(self):
        if not self.conn.recv():
            raise RuntimeError('Missing release output')
        return self.data[2:]

    def close(self):
        self.conn.send(None)
        self.process.join()
        if self.process.exitcode:
            raise RuntimeError(self.process.exitcode)


if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
