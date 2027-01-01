#include <metal_stdlib>
using namespace metal;
kernel void trust81(texture2d<float> field [[texture(0)]],texture2d<float> raw [[texture(1)]],
 texture2d<float> assessment [[texture(2)]],texture2d<float> mapping [[texture(3)]],
 texture2d<float,access::write> target [[texture(4)]],uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(target.get_width(),target.get_height())))return;
    float4 f=field.read(gid);
    if(mapping.read(uint2(0)).y>.5f||f.x>=16384.f){target.write(f,gid);return;}
    float4 r=assessment.read(uint2(0));
    if(r.x>.5f)f=raw.read(gid);
    target.write(f,gid);
}
