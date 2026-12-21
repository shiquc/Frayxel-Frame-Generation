"""Decode a private clip outside the timed path. Frames 0..120 form a ping-pong loop."""
import argparse
from pathlib import Path
import cv2

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("output", type=Path)
    p.add_argument("--start", type=int, default=0)
    args = p.parse_args()
    cap = cv2.VideoCapture(args.source)
    if not cap.isOpened() or args.start < 0:
        p.error("Check source and start frame")
    if args.start:
        cap.set(cv2.CAP_PROP_POS_FRAMES, args.start)
    try:
        with args.output.open("xb") as out:
            for _ in range(121):
                ok, frame = cap.read()
                if not ok:
                    raise ValueError("Need 121 frames from the selected starting point")
                h, w = frame.shape[:2]
                crop = frame[:w*9//16, :h*16//9]
                image = cv2.resize(crop, (1920, 1080), interpolation=cv2.INTER_AREA)
                out.write(cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes())
    finally:
        cap.release()

if __name__ == "__main__":
    main()
