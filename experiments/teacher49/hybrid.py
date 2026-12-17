"""Offline two-output fusion control. Requires the actual teacher at inference."""
import argparse

import cv2 as cv
import numpy as np

from frayxel.core import validate
from frayxel.data import read_rgb, write_rgb
from frayxel.gpu import D3D11


def pool(x):
    h, w = x.shape[:2]
    x = cv.copyMakeBorder(x, 0, -h % 4, 0, -w % 4, cv.BORDER_REPLICATE)
    return cv.resize(x, (x.shape[1]//4, x.shape[0]//4), interpolation=cv.INTER_AREA)


def features(a, b, flow, teacher):
    for other in (b, flow, teacher):
        validate(a, other)
    a, b, f, t = [cv.cvtColor(im, cv.COLOR_RGB2GRAY).astype("f") for im in (a,b,flow,teacher)]
    mean = (a+b)*.5
    change = np.abs(a-b)
    def texture(x):
        return np.abs(cv.Laplacian(x, cv.CV_32F))
    ea, eb, ef, et = map(texture, (a,b,f,t))
    signals = [change, np.abs(t-f), np.minimum(ea,eb), np.maximum(ea,eb)]
    for x, edge in ((f,ef),(t,et)):
        left, right = np.abs(x-a), np.abs(x-b)
        signals.extend([np.abs(x-mean), np.minimum(left,right), np.maximum(left,right), edge,
                        np.abs(2*edge-ea-eb)])
    cells = [pool(x) for x in signals]
    cells.extend([cv.blur(cells[k], (5,5)) for k in (0,1,4,7,9,12)])
    return np.log1p(np.stack(cells, -1))


def combine(flow, teacher, x, model):
    z = (x-model["mean"])/model["std"]
    for i in range(3):
        z = z @ model[f"w{i}"] + model[f"b{i}"]
        if i < 2:
            z = np.maximum(z, 0)
    w = 1/(1+np.exp(-z[..., 0].clip(-30,30)))
    h, width = flow.shape[:2]
    w = cv.resize(w, (4*w.shape[1], 4*w.shape[0]), interpolation=cv.INTER_LINEAR)[:h,:width]
    return np.rint(flow + (teacher.astype("f")-flow)*w[..., None]).clip(0,255).astype(np.uint8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "a", "b", "teacher", "out"):
        parser.add_argument(name)
    args = parser.parse_args()
    a, b, teacher = map(read_rgb, (args.a, args.b, args.teacher))
    with D3D11(luma8=True) as gpu, np.load(args.model) as model:
        flow = gpu.interpolate(a, b, flow_only=True)
        write_rgb(args.out, combine(flow, teacher, features(a, b, flow, teacher), dict(model)))
