// D3D11 port of the Film Line Flow profiles from lrylnx, PR #4.

cbuffer Params : register(b0) { uint2 imageSize; uint options; uint unused; }
SamplerState bilinear : register(s0);
Texture2D<float2> luma : register(t2);
Texture2D<float4> vectors : register(t3);
Texture2D<float4> cinemaLines : register(t5);
RWTexture2D<float4> dst : register(u0);
float2 readLuma(float2 p) { return luma.SampleLevel(bilinear,p/float2(imageSize),0); }

static const uint tilesX=8, tilesY=6, tileCount=48;
static const int span=160, radius=36, shifts=73, support=80, first=40;
