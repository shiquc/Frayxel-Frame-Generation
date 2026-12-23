"""Use stock tests and compare untouched HDR and performance outputs byte for byte."""
import csv
from pathlib import Path
import subprocess
import sys
import zlib

import cv2
import numpy as np

from experiments.native_luma.check import APIS, ROOT, pair
from experiments.luma_layers.check import extra, endpoints
from experiments.luma_layers.compat import decode
from experiments.native_sdr.hdr import pack, texture


def test(work, log, api, card):
    for method in ("base", "two"):
        folder = work/method/"Release"
        for name, cmd in (("realtime", [folder/f"rt_{api}_test.exe", str(card)]),
                          ("resize", [folder/f"sdr_{api}.exe", str(card), "--stress", "0"])):
            result = subprocess.run(cmd, capture_output=True, timeout=150)
            text = (result.stdout+result.stderr).decode(errors="replace")
            (work/f"{api}-{card}-{name}-{method}.txt").write_text(text, encoding="utf8")
            log.writerow([api, card, method, name, result.returncode])
            print(api, card, name, method, result.returncode, text[-160:], flush=True)


def cases(root):
    for clip, start, seq, _ in extra(root):
        if start == 380:
            a, b, _ = endpoints(seq)
            yield 3, clip, start, len(seq)-1, a, b
    rgb = texture(641, 359)
    for mode, fmt in ((1, "hdr10"), (2, "scrgb")):
        a = pack(rgb*13-0.5 if mode == 2 else rgb, fmt)
        for n in range(2, 7):
            yield mode, "moving", 0, n, a, np.roll(a, 15, axis=1)
        yield mode, "static", 0, 6, a, a
    for clip, start, seq in decode(root/"frayxel-hdr-playback-075"):
        for n in (2, 4):
            yield 1, clip, start, n, seq[0], seq[n]


def run(root, work):
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external directory")
    with (work/"api.csv").open("x", newline="", buffering=1) as f, \
            (work/"parity.csv").open("x", newline="", buffering=1) as g:
        log, parity = (csv.writer(h, lineterminator="\n") for h in (f, g))
        log.writerow("api adapter method test exit_code".split())
        parity.writerow("api adapter mode clip start n base_crc32 two_crc32 changed_bytes".split())
        for card in (1, 0):
            for api in APIS:
                test(work, log, api, card)
                with pair(work, api, card) as gpus:
                    for mode, clip, start, n, a, b in cases(root):
                        base, two = [gpu.render(a, b, n, mode) for gpu in gpus.values()]
                        changed = np.count_nonzero(base.view(np.uint8) != two.view(np.uint8))
                        parity.writerow([api, card, ("", "hdr10", "scrgb", "performance")[mode],
                                         clip, start, n, zlib.crc32(base), zlib.crc32(two), changed])
                        if changed or not np.isfinite(two).all():
                            raise ValueError((api, card, mode, clip, start, n))


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:]))
