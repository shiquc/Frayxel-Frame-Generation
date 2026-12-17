#pragma once
#include <cuda_runtime.h>
struct Layer {
    int w, h;
    cudaTextureObject_t light, flow;
    cudaSurfaceObject_t lout, fout;
};
struct Model {
    float w[121];
};
void launch(const Layer *, int, cudaTextureObject_t, cudaTextureObject_t, cudaSurfaceObject_t, const Model &,
            bool, cudaEvent_t *);
