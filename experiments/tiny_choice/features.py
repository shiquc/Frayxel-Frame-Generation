"""Inputs from two endpoints and v0.7.5 motion only. No intermediate truth here."""
import cv2
import numpy as np

SIDE = 8
LOCAL = 22


def average(x):
    h, w = x.shape[:2]
    x = x.astype(np.float32, copy=False)
    if (w|h) % SIDE:
        x = cv2.copyMakeBorder(x, 0, -h%SIDE, 0, -w%SIDE, cv2.BORDER_REPLICATE)
    return cv2.resize(x, (x.shape[1]//SIDE,x.shape[0]//SIDE),
                      interpolation=cv2.INTER_AREA)


def diff(x, y):
    return average(cv2.cvtColor(cv2.absdiff(x,y), cv2.COLOR_RGB2GRAY))


def texture(x):
    l = cv2.cvtColor(x,cv2.COLOR_RGB2GRAY)
    return average(cv2.absdiff(l,cv2.blur(l,(3,3))))


def neighborhood(x):
    return cv2.blur(x,(3,3),borderType=cv2.BORDER_REPLICATE)


def support(v, grid, h, w, t):
    # Verify each cell at the two source positions, without consulting the image at t.
    yy, xx = np.indices(v.shape[:2], dtype=np.float32)
    u = cv2.remap(grid[:,:,:2], xx-t*0.25*v[:,:,0], yy-t*0.25*v[:,:,1],
                  cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    z = cv2.remap(grid[:,:,2:], xx+(1-t)*0.25*v[:,:,0], yy+(1-t)*0.25*v[:,:,1],
                  cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    def length(d):
        mag = cv2.magnitude(d[:,:,0],d[:,:,1])
        return average(cv2.resize(mag,None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST)[:h,:w])
    return [length(d) for d in (v, u-v, z+v, u+z, v-neighborhood(v))]


def path(a, b, base, grid, v, t, xx, yy, common, direction, extra):
    h,w = base.shape[:2]
    vx,vy = [cv2.resize(v[:,:,i],None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST)[:h,:w]
             for i in (0,1)]
    x0, y0, x1, y1 = xx-t*vx, yy-t*vy, xx+(1-t)*vx, yy+(1-t)*vy
    invalid = ((np.minimum(x0,x1)<0) | (np.maximum(x0,x1)>w-1) |
               (np.minimum(y0,y1)<0) | (np.maximum(y0,y1)>h-1))
    left,right = cv2.remap(a,x0,y0,cv2.INTER_LINEAR),cv2.remap(b,x1,y1,cv2.INTER_LINEAR)
    rgb = cv2.addWeighted(left, float(1-t), right, float(t), 0)
    rgb[invalid] = base[invalid]
    ab,ba,bb,detail = common
    raw = diff(left,right)
    change = diff(rgb,base)
    detail2 = texture(rgb)
    speed, e0,e1, cyc, spread = support(v,grid,h,w,t)
    phase = t if direction==0 else 1-t
    positive = [ab, ba, bb, detail, raw, change, detail2, diff(left,base), diff(right,base),
                texture(left),texture(right),speed,e0,e1,cyc,spread]
    signals = [np.log1p(s) for s in positive]
    signals.extend([average(invalid),np.full_like(ab,phase),np.full_like(ab,extra),
                    (detail2-detail)/(detail+detail2+1),raw/(ab+raw+1),change/(ab+change+1)])
    if len(signals)!=LOCAL:
        raise ValueError("feature count")
    for s in (ab,raw,change,detail,detail2,spread,cyc):
        signals.append(np.log1p(neighborhood(s)))
    return rgb,np.stack(signals,axis=2)


def hypotheses(a,b,base,grid,bank,j,n):
    yy,xx = np.indices(base.shape[:2],dtype=np.float32)
    common = diff(a,b),diff(a,base),diff(b,base),texture(base)
    images, features = [], []
    for extra, g in enumerate((grid,bank)):
        for direction,v in enumerate((g[:,:,:2], -g[:,:,2:])):
            rgb,x = path(a,b,base,grid,v,np.float32(j/n),xx,yy,common,direction,extra)
            features.append(x)
            images.append(rgb)
    valid = []
    for i,rgb in enumerate(images):
        keep = average(cv2.transform(cv2.absdiff(rgb,base).astype(np.float32),
                                     np.ones((1,3),np.float32))) > 0
        if i >= 2:
            keep &= average(cv2.transform(cv2.absdiff(rgb,images[i-2]).astype(np.float32),
                                         np.ones((1,3),np.float32))) > 0
        valid.append(keep)
    return images, np.stack(features,axis=2), np.stack(valid,axis=2)
