"""Alternate the two DLLs on one compute queue. Exclude transfers and warmup."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib

import cv2
import numpy as np

from experiments.native_luma.build import APIS, ROOT
from experiments.luma_layers.check import extra, endpoints


def run(root, work):
    if ROOT in (work, *work.parents):
        raise ValueError("Use external storage")
    with TemporaryDirectory(dir=work) as tmp, (work/"timing.csv").open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("api adapter clip n method round ms".split())
        with (work/"probes.csv").open("x", newline="") as ledger:
            log = csv.writer(ledger, lineterminator="\n")
            log.writerow("api adapter clip start n crc32 device".split())
            for clip, start, seq, _ in extra(root):
                if start != 380 or seq[0].shape[1] != 1920:
                    continue
                a, b, out = endpoints(seq)
                n = len(seq)-1
                src, dst = Path(tmp)/"pair.bin", Path(tmp)/"out.bin"
                with src.open("wb") as pair:
                    a.tofile(pair)
                    b.tofile(pair)
                for card in (1, 0):
                    for api in APIS:
                        print(api, card, clip, n, flush=True)
                        exe = work/"two/Release"/f"sdr_{api}.exe"
                        lib = work/"base/Release"/f"frayxel_{api}.dll"
                        dst.unlink(missing_ok=True)
                        cmd = [exe, str(card), "1920", "1080", "rgba8", str(n), src, dst, "--bench", lib]
                        result = subprocess.run(cmd, capture_output=True, timeout=90)
                        if result.returncode:
                            raise RuntimeError(result.stderr)
                        times = np.fromstring(result.stdout.decode("ascii"), sep=" ")
                        if times.size != 40 or not np.all((times > 0) & (times < 1000)):
                            raise ValueError(times)
                        data = dst.read_bytes()
                        if len(data) != out.nbytes:
                            raise ValueError(len(data))
                        log.writerow([api, card, clip, start, n, zlib.crc32(data),
                                      result.stderr.decode(errors="replace").strip()])
                        for i, ms in enumerate(times):
                            method = "base" if i%4 in (1, 2) else "two"
                            w.writerow([api, card, clip, n, method, i, ms])
                        ledger.flush()
                        f.flush()


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:]))
