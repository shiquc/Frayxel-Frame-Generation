"""Exercise V2 with the registered SDR windows and score each API independently."""
from contextlib import ExitStack, contextmanager
import csv
import mmap
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zlib

import cv2
import numpy as np

from experiments.native_luma.build import APIS, ROOT
from experiments.luma_layers.check import extra, hd, samples, table
from experiments.motion_regions import check as scoring


class Reader:
    def __init__(self, stack, work, folder, api, card, method):
        self.method = method
        f = stack.enter_context((folder/(method+".bin")).open("w+b"))
        f.truncate(64 << 20)
        self.buf = stack.enter_context(mmap.mmap(f.fileno(), 0))
        exe = work/method/"Release"/f"reader_{api}.exe"
        self.proc = stack.enter_context(subprocess.Popen([exe, str(card), Path(f.name).name],
                                   cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
        stack.callback(self.stop)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                raise
        if self.proc.returncode:
            raise RuntimeError((self.proc.args, self.proc.returncode))

    def render(self, a, b, n, mode=0, follow=False):
        h, w = a.shape[:2]
        expected = ((4, np.uint8), (1, np.uint32), (4, np.float16), (4, np.uint8))[mode]
        if (a.shape != b.shape or a.dtype != b.dtype or (a.shape[2], a.dtype) != expected
                or a.nbytes*(n+1) > len(self.buf) or not 2 <= n <= 6):
            raise ValueError((a.shape, a.dtype, mode, n))
        data = np.ndarray((n+1, *a.shape), a.dtype, buffer=self.buf)
        if not follow:
            data[0] = a
        data[1] = b
        self.proc.stdin.write(f"{w} {h} {n} {mode} {int(follow)}\n".encode())
        self.proc.stdin.flush()
        result = self.proc.stdout.readline().split()
        if len(result) != 2 or result[0] != b"OK":
            raise RuntimeError((self.proc.args, result))
        self.memory = int(result[1])
        return data[2:].copy()


@contextmanager
def pair(work, api, card):
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external directory")
    with TemporaryDirectory(dir=work) as tmp, ExitStack() as stack:
        yield {m: Reader(stack, work, Path(tmp), api, card, m) for m in ("base", "two")}


def run(root, work, api, card):
    dest = work/f"{api}-{card}"
    dest.mkdir()
    with (work/"probes.csv").open() as f:
        hashes = {(r["clip"], int(r["start"]), int(r["n"])): int(r["crc32"])
                  for r in csv.DictReader(f) if r["api"] == api and int(r["adapter"]) == card}
    if len(hashes) != 14:
        raise ValueError("Expected 14 timing probes")
    with pair(work, api, card) as gpus, ExitStack() as stack:
        writers = {
            "quality": table(stack, dest, "quality", "width height changed l1 sse edge_l1 edge_pixels "
                             "extra missing temporal moving bad recover harm"),
            "regions": table(stack, dest, "regions", "region frame x y w h l1 bad"),
        }
        audit = table(stack, dest, "audit", "crc32 image_bytes probe_equal")
        for group, stream in (("extra", extra(root)), ("hd", hd(root)),
                              ("main", samples(root/"frayxel-game-library"))):
            print(api, card, group, flush=True)
            for clip, start, seq, _ in stream:
                key = (clip, start, len(seq)-1)

                def render(gpu, a, b, n, out):
                    out[:] = gpu.render(a, b, n)
                    if cv2.minMaxLoc(cv2.extractChannel(out.reshape(-1, 1, 4), 3))[0] != 255:
                        raise ValueError(("alpha", key))
                    code = zlib.crc32(out)
                    compare = key in hashes and gpu.method == "two"
                    audit.writerow([*key, card, gpu.method, code, gpu.memory,
                                    int(code == hashes[key]) if compare else ""])

                # Keep the D3D11 reference metrics, replace only the dispatch.
                with patch.object(scoring, "rgba", render):
                    scoring.measure(clip, start, seq, False, card, gpus, writers, dest, {})


if __name__ == "__main__":
    cv2.setNumThreads(2)
    root, work = (Path(s).resolve() for s in sys.argv[1:3])
    for card in (map(int, sys.argv[3:]) if sys.argv[3:] else (1, 0)):
        for api in APIS:
            run(root, work, api, card)
