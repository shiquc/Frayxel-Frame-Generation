"""Check and view the 320 x 180 RGBA8 demo. Python standard library only."""
from pathlib import Path
import struct
import zlib

W, H = 320, 180
SIZE = W * H * 4


def chunk(tag, payload):
    return (struct.pack(">I", len(payload)) + tag + payload +
            struct.pack(">I", zlib.crc32(tag + payload)))

def write_png(path, width, height, scans):
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                           chunk(b"IDAT", zlib.compress(scans)) + chunk(b"IEND", b""))


def preview():
    scans = bytearray()
    for rate in range(2, 7):
        raw = Path(f"generated{rate}.rgba").read_bytes()
        if len(raw) != SIZE * (rate - 1):
            raise ValueError(f"Invalid {rate}x output size")
        frames = [raw[i:i+SIZE] for i in range(0, len(raw), SIZE)]
        if any(len(set(image[0::4])) < 2 for image in frames):
            raise ValueError(f"Empty or flat {rate}x output")
        if len(set(frames)) != len(frames):
            raise ValueError(f"Duplicate intermediate frames in {rate}x motion test")
        pad = bytes([28, 34, 40]) * W * (6 - rate)
        for y in range(H):
            scans.append(0)
            for frame in frames:
                row = bytearray(frame[y*W*4:(y+1)*W*4])
                del row[3::4]
                scans.extend(row)
            scans.extend(pad)
    write_png("preview.png", W * 5, H * 5, scans)
    print("preview.png: one row per multiplier, 2x through 6x, left to right in time.")


if __name__ == "__main__":
    preview()
