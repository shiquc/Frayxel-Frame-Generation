// Experimental CUDA port of the four-trial GPU path. Pixel centers are at (x,y).
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include "launch.h"

#define DEV __device__ __forceinline__
using V = float2;
using T = cudaTextureObject_t;
using S = cudaSurfaceObject_t;
DEV V operator+(V a, V b) { return {a.x + b.x, a.y + b.y}; }
DEV V operator-(V a, V b) { return {a.x - b.x, a.y - b.y}; }
DEV V operator*(V a, float b) { return {a.x * b, a.y * b}; }
DEV V add(V a, float b) { return {a.x + b, a.y + b}; }
DEV V floor2(V a) { return {floorf(a.x), floorf(a.y)}; }
DEV float sq(V a) { return a.x * a.x + a.y * a.y; }
DEV float len(V a) { return sqrtf(sq(a)); }
DEV float sat(float x) { return __saturatef(x); }
DEV unsigned short halfBits(float x) { return __half_as_ushort(__float2half_rn(x)); }
DEV float4 rgba(T src, V p) { return tex2D<float4>(src, p.x + .5f, p.y + .5f); }
DEV float luma(float4 a) { return .299f * a.x + .587f * a.y + .114f * a.z; }

__global__ void down(T a, T b, S dst, int w, int h) {
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= w || y >= h)
        return;
    V p = {float(x), float(y)};
    V z = b ? V{luma(rgba(a, p)), luma(rgba(b, p))} : tex2D<V>(a, 2 * x + 1.f, 2 * y + 1.f);
    surf2Dwrite(make_ushort2(halfBits(z.x), halfBits(z.y)), dst, x * 4, y);
}

DEV V motion(T t, V p, bool rev) {
    float4 v = tex2D<float4>(t, (p.x + .5f) * .25f, (p.y + .5f) * .25f);
    return rev ? V{v.z, v.w} : V{v.x, v.y};
}
DEV float consistent(float v, float a, float b, float c, float d) {
    float lo = fmaxf(fminf(a, b), fminf(c, d)), hi = fminf(fmaxf(a, b), fmaxf(c, d));
    float mid = fminf(fmaxf(v, fminf(lo, hi)), fmaxf(lo, hi));
    float support = fminf(fabsf(a) + fabsf(b), fabsf(c) + fabsf(d));
    return v + sat(fminf(support, fabsf(v))) * (mid - v);
}
DEV V priorAt(T t, V p, bool r) {
    V v = motion(t, p, r), a = motion(t, p - V{4, 0}, r), b = motion(t, p + V{4, 0}, r);
    V c = motion(t, p - V{0, 4}, r), d = motion(t, p + V{0, 4}, r);
    return V{consistent(v.x, a.x, b.x, c.x, d.x), consistent(v.y, a.y, b.y, c.y, d.y)} * 2;
}

// Cache the fixed side of each patch in per-thread registers across trials.
template <int taps> struct Patch {
    T t;
    V p;
    float step, ref[taps];
    bool rev;
    DEV V tap(int i) const {
        int x, y;
        if constexpr (taps == 13) {
            x = (2 * i) % 5 - 2;
            y = (2 * i) / 5 - 2;
        } else {
            constexpr int n = taps == 9 ? 3 : 5;
            x = i % n - n / 2;
            y = i / n - n / 2;
        }
        float s = (taps == 9 && x * y == 0 && step > 3) ? 12.f : step;
        return V{float(x), float(y)} * s + p;
    }
    DEV void init() {
#pragma unroll
        for (int i = 0; i < taps; i++) {
            V q = tap(i), v = tex2D<V>(t, q.x, q.y);
            ref[i] = rev ? v.y : v.x;
        }
    }
    DEV float cost(V d) const {
        float total = 0;
#pragma unroll
        for (int i = 0; i < taps; i++) {
            V q = tap(i) + d, v = tex2D<V>(t, q.x, q.y);
            total += fabsf(ref[i] - (rev ? v.x : v.y));
        }
        return taps == 13 ? total * (25.f / 13.f) : total;
    }
};

template <int N> __device__ V search(T t, T grid, V p, bool r, int edge) {
    V center = add(add(p, .5f) * .5f, -.5f);
    V prior = grid ? priorAt(grid, center, r) : V{};
    float speed = len(prior);
    Patch<N> patch;
    patch.t = t;
    patch.p = add(p, .5f);
    patch.rev = r;
    patch.step = N == 9 ? (sq(prior) > 576 ? 7.f : 3.f) : (edge > 100 ? 1.85f : 1.5f);
    patch.init();
    V best = {};
    float strength = .003f + .117f * sat(speed), cost = patch.cost(best);
    if (cost == 0)
        return best;
    cost += strength * fminf(speed, 4) * sat(cost * 8);
    auto trial = [&](V d, float penalty) {
        float v = patch.cost(d) + penalty;
        if (v < cost) {
            best = d;
            cost = v;
        }
    };
    V g = add(p, .5f) * .125f;
    if constexpr (N == 9) {
#ifdef FX_LOCAL
        // Dev36: use the residual only as a trigger, then compare integer alternatives.
        float fit = patch.cost(prior);
        if (fit > 0.6f && fit < cost) {
            V base = {rintf(prior.x), rintf(prior.y)};
#pragma unroll 1
            for (int i = 0; i < 5; i++) {
                V offset = i == 0 ? V{} : i == 1 ? V{1, 0} : i == 2 ? V{-1, 0} : i == 3 ? V{0, 1} : V{0, -1};
                V d = base + offset;
                trial(d, strength * len(d - prior));
            }
        } else if (fit < cost) {
            cost = fit;
            best = prior;
        }
#else
        trial(prior, 0);
#endif
        V cell = floor2(g), f = g - cell;
#pragma unroll
        for (int j = 0; j < 2; j++) {
            if (j)
                cell = cell + V{float((f.x > .5f) - (f.x < .5f)), float((f.y > .5f) - (f.y < .5f))};
            V d = motion(grid, add(cell * 4, 1.5f), r) * 2;
            trial(d, .01f * fminf(len(d - prior), 4));
        }
    } else {
        int radius = !grid ? 4 : (N == 13 ? 1 : 2);
        V base = {rintf(prior.x), rintf(prior.y)};
#pragma unroll 1
        for (int y = -radius; y <= radius; y++) {
#pragma unroll 1
            for (int x = -radius; x <= radius; x++) {
                V d = base + V{float(x), float(y)};
                trial(d, strength * len(d - prior));
            }
        }
        if (!grid && cost > 1) {
            V anchor = best;
#pragma unroll 1
            for (int i = 0; i < 9; i++)
                if (i != 4) {
                    V d = anchor + V{float(i / 3 - 1), float(i % 3 - 1)} * .5f;
                    trial(d, strength * len(d));
                }
        }
        if (grid && edge > 100 && edge <= 200 && cost > 2 && sq(prior) < 9) {
#pragma unroll 1
            for (int i = 0; i < 16; i++) {
                float s = 4.f * (i % 4 - 2);
                V d = i < 8 ? V{8, s} : V{-s, 8};
                trial(d * ((i & 4) ? -1.f : 1.f), .32f);
            }
        }
        if (grid && edge > 200 && edge <= 400 && cost > 1) {
#pragma unroll 1
            for (int i = 0; i < 4; i++) {
                V axis = i < 2 ? V{1, 0} : V{0, 1};
                V d = motion(grid, center + axis * ((i & 1) ? -4.f : 4.f), r) * 2;
                if (len(d) > fmaxf(speed + 2, 4))
                    trial(d, .08f * fminf(len(d - prior), 4));
            }
        }
        if (grid) {
            float span = N == 13 && cost > 1 ? 4.f : 3.f;
            V cell = floor2(add(g, -.5f));
#pragma unroll 1
            for (int i = 0; i < 4; i++) {
                V corner = {float(i & 1), float(i >> 1)};
                V neighbor = add(cell, .5f) + add(corner, -.5f) * span;
                V d = motion(grid, add(neighbor * 4, -.5f), r) * 2;
                float penalty = N == 13 && len(d) > speed + 1 ? .02f : .08f;
                trial(d, penalty * fminf(len(d - prior), 4));
            }
        }
    }
    return best;
}

template <int N> __global__ void estimate(T t, T grid, S dst, int w, int h) {
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (4 * x >= w || 4 * y >= h)
        return;
    V p = {fminf(4 * x + 1.5f, w - 1.f), fminf(4 * y + 1.5f, h - 1.f)};
    V a = search<N>(t, grid, p, false, max(w, h)), b = search<N>(t, grid, p, true, max(w, h));
    surf2Dwrite(make_ushort4(halfBits(a.x), halfBits(a.y), halfBits(b.x), halfBits(b.y)), dst, x * 8, y);
}

DEV float diff(float4 a, float4 b) {
    return fmaxf(fabsf(a.x - b.x), fmaxf(fabsf(a.y - b.y), fabsf(a.z - b.z)));
}
DEV float4 mix(float4 a, float4 b, float v) {
    return {a.x + v * (b.x - a.x), a.y + v * (b.y - a.y), a.z + v * (b.z - a.z), 1};
}
DEV float low(float4 a) { return fminf(a.x, fminf(a.y, a.z)); }
struct Candidate {
    float4 rgb, f;
    V mirror;
    bool outside, invalid;
};
struct Images {
    T a, b, grid;
    int w, h;
    DEV bool out(V p) const { return p.x < 0 || p.y < 0 || p.x > w - 1 || p.y > h - 1; }
    DEV bool white(V p) const { return !out(p) && low(rgba(a, p)) >= .95f && low(rgba(b, p)) >= .95f; }
    DEV Candidate warp(V p, bool r) const {
        V start = p + motion(grid, p, !r) * .5f;
        V initial = motion(grid, start, r), next = p - initial * .5f;
        V q = p - motion(grid, next, r) * .5f, v = motion(grid, q, r);
        if (!out(start) && len(start - p) > len(q - p) + 1 && sq(start - next) <= sq(q + v * .5f - p) + 1) {
            q = start;
            v = initial;
        }
        V end = q + v, back = motion(grid, end, !r);
        float4 rgb = rgba(r ? b : a, q);
        float4 f = {diff(rgb, rgba(r ? a : b, end)), fminf(len(v + back) / (1 + .1f * len(v)), 4),
                    fminf(len(q + v * .5f - p), 4), fminf(len(v) / 16, 4)};
        return {rgb, f, p * 2 - q, out(end), out(q)};
    }
};
DEV float repair(float e, float other, float mismatch) {
    return sat(16 * (fminf(other, mismatch) - e)) * sat(1 - 3 * e);
}
DEV float hidden(float h) {
    // Approximate the trained tanh activation on Turing or newer.
    float y;
    asm("tanh.approx.f32 %0, %1;" : "=f"(y) : "f"(h));
    return y;
}
DEV float term(float h, float4 f, const float *w) {
    h += f.x * w[0];
    h += f.y * w[12];
    h += f.z * w[24];
    h += f.w * w[36];
    return hidden(h);
}
DEV unsigned char byteOf(float v) { return (unsigned char)__float2uint_rn(sat(v) * 255); }
template <bool ai> __global__ void compose(Images im, S output, Model m) {
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= im.w || y >= im.h)
        return;
    V p = {float(x), float(y)};
    Candidate a = im.warp(p, false), b = im.warp(p, true);
    float4 fromA = rgba(im.b, a.mirror), fromB = rgba(im.a, b.mirror);
    float mismatch = diff(a.rgb, b.rgb);
    float ea = a.invalid || im.out(a.mirror) ? 1 : diff(a.rgb, fromA);
    float eb = b.invalid || im.out(b.mirror) ? 1 : diff(b.rgb, fromB);
    a.rgb = mix(a.rgb, fromB, repair(eb, ea, mismatch));
    b.rgb = mix(b.rgb, fromA, repair(ea, eb, mismatch));
    float4 left = rgba(im.a, p), right = rgba(im.b, p), raw = mix(left, right, .5f);
    float change = diff(left, right), disagree = diff(a.rgb, b.rgb);
    bool hud =
        low(left) >= .85f && low(right) >= .85f && change < .125f &&
        (im.white(p + V{1, 0}) || im.white(p - V{1, 0}) || im.white(p + V{0, 1}) || im.white(p - V{0, 1}));
    float4 rgb = hud ? raw : mix(a.rgb, b.rgb, .5f);
    if (ai && !hud && (disagree != 0 || diff(a.rgb, raw) != 0)) {
        float sa = m.w[120], sb = sa;
#pragma unroll
        for (int i = 0; i < 12; i++) {
            const float *w = m.w + i;
            float h = w[96] + disagree * w[60] + change * w[72];
            sa += term(h + float(a.outside) * w[48], a.f, w) * w[108];
            sb += term(h + float(b.outside) * w[48], b.f, w) * w[108];
        }
        if (a.invalid)
            sa = -1e9f;
        if (b.invalid)
            sb = -1e9f;
        float peak = fmaxf(fmaxf(sa, sb), 0);
        float u = __expf(sa - peak), v = __expf(sb - peak), z = __expf(-peak), s = 1 / (u + v + z);
        u *= s;
        v *= s;
        z *= s;
        rgb = {a.rgb.x * u + b.rgb.x * v + raw.x * z, a.rgb.y * u + b.rgb.y * v + raw.y * z,
               a.rgb.z * u + b.rgb.z * v + raw.z * z, 1};
    }
    surf2Dwrite(make_uchar4(byteOf(rgb.x), byteOf(rgb.y), byteOf(rgb.z), 255), output, x * 4, y);
}

void launch(const Layer *levels, int count, T a, T b, S out, const Model &model, bool ai,
            cudaEvent_t *stamps) {
    const dim3 block(16, 8);
    auto groups = [](int w, int h) { return dim3((w + 15) / 16, (h + 7) / 8); };
    auto mark = [&](int i) {
        cudaError_t status = cudaEventRecord(stamps[i]);
        if (status != cudaSuccess)
            throw status;
    };
    mark(0);
    for (int i = 0; i < count; i++) {
        auto &l = levels[i];
        down<<<groups(l.w, l.h), block>>>(i ? levels[i - 1].light : a, i ? 0 : b, l.lout, l.w, l.h);
    }
    mark(1);
    T grid = 0;
    for (int i = count - 1; i >= 0; i--) {
        auto &l = levels[i];
        auto n = groups((l.w + 3) / 4, (l.h + 3) / 4);
        if (l.w > 400 || l.h > 400) {
            if (i == 0 && grid)
                estimate<9><<<n, block>>>(l.light, grid, l.fout, l.w, l.h);
            else
                estimate<13><<<n, block>>>(l.light, grid, l.fout, l.w, l.h);
        } else
            estimate<25><<<n, block>>>(l.light, grid, l.fout, l.w, l.h);
        grid = l.flow;
    }
    mark(2);
    Images im = {a, b, grid, levels[0].w, levels[0].h};
    if (ai)
        compose<true><<<groups(im.w, im.h), block>>>(im, out, model);
    else
        compose<false><<<groups(im.w, im.h), block>>>(im, out, model);
    mark(3);
}
