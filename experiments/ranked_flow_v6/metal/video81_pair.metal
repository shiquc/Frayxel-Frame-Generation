#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;


// Preserve long, thin stationary lines on a moving surface. Require
// matching endpoints in both frames to avoid pinning short moving glyphs.
inline bool fixedHairline(texture2d<float> a,texture2d<float> b,uint2 id) {
    float3 c=b.read(id).rgb;
    if(min3(c.r,c.g,c.b)<.39f || any(abs(c-a.read(id).rgb)>.008f))return false;
    constexpr sampler nearest(coord::pixel,filter::nearest,address::clamp_to_edge);
    float2 p=float2(id)+.5f;
    float3 h=min(abs(b.sample(nearest,p+float2(2,0)).rgb-c),abs(b.sample(nearest,p-float2(2,0)).rgb-c));
    float3 v=min(abs(b.sample(nearest,p+float2(0,2)).rgb-c),abs(b.sample(nearest,p-float2(0,2)).rgb-c));
    float x=max3(h.x,h.y,h.z),y=max3(v.x,v.y,v.z);
    if(max(x,y)<.16f)return false;
    float2 dir=x>y?float2(0,1):float2(1,0);
    float3 nearDiff=max(abs(b.sample(nearest,p+dir*7.f).rgb-c),abs(b.sample(nearest,p-dir*7.f).rgb-c));
    float3 farDiff=max(abs(a.sample(nearest,p+dir*83.f).rgb-c),abs(a.sample(nearest,p-dir*83.f).rgb-c));
    return all(max(nearDiff,farDiff)<.018f);
}

struct Settings
{
    uint2 size;
    uint coarsest;
    uint passValue;
    float4 weights[31];
};

// Solve p=(1-t)A+tB analytically when the two RGB profiles constrain an
// ordered scale and translation. This avoids fixed-point divergence on zoom.
inline float4 axisColor81(texture2d<float> imageA,texture2d<float> imageB,texture2d<float> mapping,float4 params,uint2 gid,float t){
    constexpr sampler pix(coord::pixel,filter::linear,address::clamp_to_edge);
    float2 n=params.y<1.5f?float2(1,0):float2(0,1);
    float size=dot(n,float2(imageA.get_width(),imageA.get_height()));
    float scale=params.z,delta=params.w;
    float2 p=float2(gid)+.5f;
    float x=dot(p,n)/size-.5f;
    float logScale=log(scale);
    float uniform=exp(logScale*t);
    float depth=1.f/((1.f-t)+t/scale);
    float confidence=smoothstep(.65f,.92f,params.x);
    float factor=mix(depth,uniform,confidence);
    float progress=abs(scale-1.f)<.005f?t:(factor-1.f)/(scale-1.f);
    float u=(x-progress*delta)*scale/factor+delta;
    float kappa=1.f-2.f*scale*progress/factor;
    float v=u;
    for(int j=0;j<4;j++){
        float residual=mapping.sample(pix,float2((v+.5f)*512.f,1.5f)).x;
        v=u+kappa*residual;
    }
    float residual=mapping.sample(pix,float2((v+.5f)*512.f,1.5f)).x;
    float src=(v-residual-delta)/scale;
    float dest=v+residual;
    float2 a=p+n*((src-x)*size),b=p+n*((dest-x)*size);
    float3 ca=imageA.sample(pix,a).rgb,cb=imageB.sample(pix,b).rgb;
    float k=t;
    float loss=1.f-smoothstep(.14f,.49f,params.x);
    float ea=length(ca),eb=length(cb);
    float disagree=abs(ea-eb)/(ea+eb+.03f);
    float disappear=smoothstep(.25f,.88f,disagree);
    k=clamp(k+loss*disappear*t*(1.f-t)*1.56f*sign(ea-eb),0.f,1.f);
    if(abs(src)>.5f)k=1;
    if(abs(dest)>.5f)k=0;
    return float4(mix(ca,cb,k),1);
}

kernel void composeAt(constant Settings& _164 [[buffer(0)]], texture2d<float> vectors [[texture(0)]], texture2d<float> imageB [[texture(1)]], texture2d<float> imageA [[texture(2)]], texture2d<float, access::write> outputImage [[texture(3)]], texture2d<float, access::write> mirroredImage [[texture(4)]], texture2d<float> mapping [[texture(5)]], sampler linearClamp [[sampler(0)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    uint2 _1285 = uint2(gl_GlobalInvocationID.xy);
    do
    {
        if (any(_1285 >= _164.size))
        {
            break;
        }
        float4 axes=mapping.read(uint2(0));
        if(axes.y>.5f){
            if ((_164.passValue & 2u) == 0u) outputImage.write(axisColor81(imageA,imageB,mapping,axes,gl_GlobalInvocationID.xy,_164.weights[30].y),gl_GlobalInvocationID.xy);
            if ((_164.passValue & 4u) == 0u) mirroredImage.write(axisColor81(imageA,imageB,mapping,axes,gl_GlobalInvocationID.xy,_164.weights[0].x),gl_GlobalInvocationID.xy);
            break;
        }
        if (fixedHairline(imageA,imageB,gl_GlobalInvocationID.xy)) {
            float4 still=float4(imageB.read(gl_GlobalInvocationID.xy).rgb,1);
            if ((_164.passValue & 2u) == 0u) outputImage.write(still,gl_GlobalInvocationID.xy);
            if ((_164.passValue & 4u) == 0u) mirroredImage.write(still,gl_GlobalInvocationID.xy);
            break;
        }
        uint2 _1409 = uint2(vectors.get_width(), vectors.get_height());
        if (vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_1409.x), float(_1409.y)) * 4.0)), level(0.0)).x >= 16384.0)
        {
            if ((_164.passValue & 2u) == 0u) outputImage.write(float4(imageA.read(uint2(_1285), 0).xyz, 1.0), uint2(_1285));
            if ((_164.passValue & 4u) == 0u) mirroredImage.write(float4(imageB.read(uint2(_1285), 0).xyz, 1.0), uint2(_1285));
            break;
        }
        float2 PHASE = _164.weights[30].yz;
        if ((_164.passValue & 2u) == 0u) {
            float4 _6480;
            do
            {
                float4 _1477 = imageA.read(uint2(_1285), 0);
                uint2 _1665 = uint2(vectors.get_width(), vectors.get_height());
                if (all(vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_1665.x), float(_1665.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_1477.xyz == imageB.read(uint2(_1285), 0).xyz))
                {
                    _6480 = float4(_1477.xyz, 1.0);
                    break;
                }
                float2 _1720 = float2(_1285);
                uint2 _2021 = uint2(vectors.get_width(), vectors.get_height());
                float2 _1861 = _1720 + (vectors.sample(linearClamp, ((_1720 + float2(0.5)) / (float2(float(_2021.x), float(_2021.y)) * 4.0)), level(0.0)).zw * PHASE.x);
                uint2 _2059 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2083 = vectors.sample(linearClamp, ((_1861 + float2(0.5)) / (float2(float(_2059.x), float(_2059.y)) * 4.0)), level(0.0));
                float2 _2058 = float2(_2083.x, _2083.y);
                float2 _1869 = _1720 - (_2058 * PHASE.x);
                uint2 _2097 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2121 = vectors.sample(linearClamp, ((_1869 + float2(0.5)) / (float2(float(_2097.x), float(_2097.y)) * 4.0)), level(0.0));
                float2 _1876 = _1720 - (float2(_2121.x, _2121.y) * PHASE.x);
                uint2 _2135 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2159 = vectors.sample(linearClamp, ((_1876 + float2(0.5)) / (float2(float(_2135.x), float(_2135.y)) * 4.0)), level(0.0));
                float2 _2134 = float2(_2159.x, _2159.y);
                float2 _1882 = _1861 - _1869;
                float2 _1889 = (_1876 + (_2134 * PHASE.x)) - _1720;
                float2 _6427;
                float2 _6428;
                if (((!(any(_1861 < float2(0.0)) || any(_1861 > (float2(_164.size) - float2(1.0))))) && (length(_1861 - _1720) > (length(_1876 - _1720) + 1.0))) && (dot(_1882, _1882) <= (dot(_1889, _1889) + 1.0)))
                {
                    _6428 = _2058;
                    _6427 = _1861;
                }
                else
                {
                    _6428 = _2134;
                    _6427 = _1876;
                }
                float2 _1919 = _6427 + _6428;
                uint2 _2187 = uint2(vectors.get_width(), vectors.get_height());
                float2 _1926 = fract(_6427);
                float2 _1946 = _6427 + (((_1926 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6427 - _1720), 0.0, 1.0))) * (float2(1.0) - _1926)) * ((_1926 * 2.0) - float2(1.0)));
                float2 _1961 = _1720 + ((_1720 - _1946) * (PHASE.y / PHASE.x));
                float4 _2233 = imageA.sample(linearClamp, ((_1946 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _2236 = float3(_2233.x, _2233.y, _2233.z);
                float3 _2262 = abs(_2236 - imageB.sample(linearClamp, ((_1919 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                float4 _1997 = float4(fast::max(_2262.x, fast::max(_2262.y, _2262.z)), fast::min(length(_6428 + vectors.sample(linearClamp, ((_1919 + float2(0.5)) / (float2(float(_2187.x), float(_2187.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_6428))), 4.0), fast::min(length((_6427 + (_6428 * PHASE.x)) - _1720), 4.0), fast::min(length(_6428) * 0.0625, 4.0));
                float4 _6384 = float4(float(any(_1919 < float2(0.0)) || any(_1919 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6427 < float2(0.0)) || any(_6427 > (float2(_164.size) - float2(1.0)))));
                float2 _1723 = float2(_1285);
                uint2 _2513 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2537 = vectors.sample(linearClamp, ((_1723 + float2(0.5)) / (float2(float(_2513.x), float(_2513.y)) * 4.0)), level(0.0));
                float2 _2353 = _1723 + (float2(_2537.x, _2537.y) * PHASE.y);
                uint2 _2551 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2550 = vectors.sample(linearClamp, ((_2353 + float2(0.5)) / (float2(float(_2551.x), float(_2551.y)) * 4.0)), level(0.0)).zw;
                float2 _2361 = _1723 - (_2550 * PHASE.y);
                uint2 _2589 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2368 = _1723 - (vectors.sample(linearClamp, ((_2361 + float2(0.5)) / (float2(float(_2589.x), float(_2589.y)) * 4.0)), level(0.0)).zw * PHASE.y);
                uint2 _2627 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2626 = vectors.sample(linearClamp, ((_2368 + float2(0.5)) / (float2(float(_2627.x), float(_2627.y)) * 4.0)), level(0.0)).zw;
                float2 _2374 = _2353 - _2361;
                float2 _2381 = (_2368 + (_2626 * PHASE.y)) - _1723;
                float2 _6429;
                float2 _6430;
                if (((!(any(_2353 < float2(0.0)) || any(_2353 > (float2(_164.size) - float2(1.0))))) && (length(_2353 - _1723) > (length(_2368 - _1723) + 1.0))) && (dot(_2374, _2374) <= (dot(_2381, _2381) + 1.0)))
                {
                    _6430 = _2550;
                    _6429 = _2353;
                }
                else
                {
                    _6430 = _2626;
                    _6429 = _2368;
                }
                float2 _2411 = _6429 + _6430;
                uint2 _2679 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2703 = vectors.sample(linearClamp, ((_2411 + float2(0.5)) / (float2(float(_2679.x), float(_2679.y)) * 4.0)), level(0.0));
                float2 _2418 = fract(_6429);
                float2 _2438 = _6429 + (((_2418 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6429 - _1723), 0.0, 1.0))) * (float2(1.0) - _2418)) * ((_2418 * 2.0) - float2(1.0)));
                float2 _2453 = _1723 + ((_1723 - _2438) * (PHASE.x / PHASE.y));
                float3 _2728 = imageB.sample(linearClamp, ((_2438 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _2750 = imageA.sample(linearClamp, ((_2411 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _2754 = abs(_2728 - float3(_2750.x, _2750.y, _2750.z));
                float4 _2489 = float4(fast::max(_2754.x, fast::max(_2754.y, _2754.z)), fast::min(length(_6430 + float2(_2703.x, _2703.y)) / (1.0 + (0.100000001490116119384765625 * length(_6430))), 4.0), fast::min(length((_6429 + (_6430 * PHASE.y)) - _1723), 4.0), fast::min(length(_6430) * 0.0625, 4.0));
                float3 _1728 = imageA.read(uint2(_1285), 0).xyz;
                float3 _1732 = imageB.read(uint2(_1285), 0).xyz;
                float3 _2797 = abs(_1728 - _1732);
                float4 _6336 = _1997;
                float4 _6337 = _6384;
                float4 _6351 = _2489;
                float4 _6352 = float4(float(any(_2411 < float2(0.0)) || any(_2411 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6429 < float2(0.0)) || any(_6429 > (float2(_164.size) - float2(1.0)))));
                float3 _2996 = imageB.sample(linearClamp, ((_1961 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _3018 = imageA.sample(linearClamp, ((_2453 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _3021 = float3(_3018.x, _3018.y, _3018.z);
                float3 _3022 = abs(_2236 - _2728);
                float _3036 = fast::max(_3022.x, fast::max(_3022.y, _3022.z));
                float3 _3051 = abs(_2236 - _2996);
                float _2870 = ((_6337.w > 0.0) || (any(_1961 < float2(0.0)) || any(_1961 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_3051.x, fast::max(_3051.y, _3051.z));
                float3 _3080 = abs(_2728 - _3021);
                float _2882 = ((_6352.w > 0.0) || (any(_2453 < float2(0.0)) || any(_2453 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_3080.x, fast::max(_3080.y, _3080.z));
                float _2898 = fast::clamp((16.0 * fast::min(fast::max(_2797.x, fast::max(_2797.y, _2797.z)), fast::min(_2870, _2882))) - 0.25, 0.0, 1.0);
                float3 _2924 = mix(_2236, _3021, float3((fast::clamp(16.0 * (fast::min(_2870, _3036) - _2882), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2882), 0.0, 1.0)) * (1.0 - (_2898 * fast::clamp((0.25 * _6351.z) - 0.25, 0.0, 1.0)))));
                float3 _2931 = mix(_2728, _2996, float3((fast::clamp(16.0 * (fast::min(_2882, _3036) - _2870), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2870), 0.0, 1.0)) * (1.0 - (_2898 * fast::clamp((0.25 * _6336.z) - 0.25, 0.0, 1.0)))));
                float3 _3127 = abs(_2924 - _2996);
                float3 _3142 = abs(_2931 - _3021);
                float3 _3157 = abs(_2924 - _2931);
                float _2950 = 0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_3157.x, fast::max(_3157.y, _3157.z)), 0.0, 1.0));
                float3 _2959 = mix(_2924, _2996, float3((_2870 < 1.0) ? _2950 : 0.0));
                float3 _2969 = mix(_2931, _3021, float3((_2882 < 1.0) ? _2950 : 0.0));
                _6384 = _6384;
                float3 _1749 = (_1728 * PHASE.y) + (_1732 * PHASE.x);
                float3 _3172 = abs(_2959 - _2969);
                float3 _3187 = abs(_1728 - _1732);
                _6384.y = fast::max(_3172.x, fast::max(_3172.y, _3172.z));
                _6384.z = fast::max(_3187.x, fast::max(_3187.y, _3187.z));
                bool _6434;
                do
                {
                    if (_6384.z <= 0.0040000001899898052215576171875)
                    {
                        float3 _3204 = (_1728 + _1732) * 0.5;
                        float _3236 = fast::max(_3204.x, fast::max(_3204.y, _3204.z));
                        if ((_3236 >= 0.875) && ((_3236 - fast::min(_3204.x, fast::min(_3204.y, _3204.z))) >= 0.60000002384185791015625))
                        {
                            uint2 _3280 = uint2(vectors.get_width(), vectors.get_height());
                            float4 _3304 = vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_3280.x), float(_3280.y)) * 4.0)), level(0.0));
                            float3 _3330 = abs(_1728 - imageB.sample(linearClamp, (((float2(_1285) + _3304.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                            float4 _3366 = imageA.sample(linearClamp, (((float2(_1285) + _3304.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                            float3 _3370 = abs(_1732 - float3(_3366.x, _3366.y, _3366.z));
                            _6434 = fast::max(fast::max(_3330.x, fast::max(_3330.y, _3330.z)), fast::max(_3370.x, fast::max(_3370.y, _3370.z))) > 0.119999997317790985107421875;
                            break;
                        }
                    }
                    _6434 = false;
                    break;
                } while(false);
                float3 _6449;
                float3 _6467;
                if (_6434)
                {
                    _6467 = _1749;
                    _6449 = _1749;
                }
                else
                {
                    _6467 = _2969;
                    _6449 = _2959;
                }
                float3 _3399 = abs(_1728 - _1732);
                float3 _6448;
                float3 _6466;
                if (all(fast::min(_1728, _1732) >= float3(0.85000002384185791015625)) && (fast::max(_3399.x, fast::max(_3399.y, _3399.z)) < 0.125))
                {
                    int2 _1786 = int2(_1285);
                    int2 _1788 = _1786 + int2(1, 0);
                    bool _6435;
                    do
                    {
                        if (any(_1788 < int2(0)) || any(_1788 >= int2(_164.size)))
                        {
                            _6435 = false;
                            break;
                        }
                        _6435 = all(fast::min(imageA.read(uint2(_1788), 0).xyz, imageB.read(uint2(_1788), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1791 = _1786 - int2(1, 0);
                    bool _6436;
                    do
                    {
                        if (any(_1791 < int2(0)) || any(_1791 >= int2(_164.size)))
                        {
                            _6436 = false;
                            break;
                        }
                        _6436 = all(fast::min(imageA.read(uint2(_1791), 0).xyz, imageB.read(uint2(_1791), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1795 = _1786 + int2(0, 1);
                    bool _6437;
                    do
                    {
                        if (any(_1795 < int2(0)) || any(_1795 >= int2(_164.size)))
                        {
                            _6437 = false;
                            break;
                        }
                        _6437 = all(fast::min(imageA.read(uint2(_1795), 0).xyz, imageB.read(uint2(_1795), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1799 = _1786 - int2(0, 1);
                    bool _6438;
                    do
                    {
                        if (any(_1799 < int2(0)) || any(_1799 >= int2(_164.size)))
                        {
                            _6438 = false;
                            break;
                        }
                        _6438 = all(fast::min(imageA.read(uint2(_1799), 0).xyz, imageB.read(uint2(_1799), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    float3 _6452;
                    float3 _6470;
                    if (((_6435 || _6436) || _6437) || _6438)
                    {
                        _6384.w = 1.0;
                        _6384.y = 0.0;
                        _6470 = _1749;
                        _6452 = _1749;
                    }
                    else
                    {
                        _6470 = _6467;
                        _6452 = _6449;
                    }
                    _6466 = _6470;
                    _6448 = _6452;
                }
                else
                {
                    _6466 = _6467;
                    _6448 = _6449;
                }
                float4 _6366 = _1997;
                float4 _6367 = _6384;
                float4 _6376 = _2489;
                float2 _1438 = float2(fast::max(_3127.x, fast::max(_3127.y, _3127.z)), fast::max(_3142.x, fast::max(_3142.y, _3142.z)));
                float _1519 = _1438.y - _1438.x;
                float _1576 = fast::max(fast::max(_6366.z, _6376.z), 0.25 * length((((_1961 - float2(_1285)) * PHASE.x) + ((_2453 - float2(_1285)) * PHASE.y)) * 2.0));
                float _1581 = fast::min(_1438.x, _1438.y);
                float3 _1603 = mix(((_6448 * PHASE.y) + (_6466 * PHASE.x)) + ((_6448 - _6466) * (0.3499999940395355224609375 * ((fast::clamp(4.0 * _1519, -1.0, 1.0) + (_1519 / ((_1438.x + _1438.y) + 0.039999999105930328369140625))) * fast::min(PHASE.x, PHASE.y)))), _1749, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _1576) + (2.0 * _1581)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _1581, 0.0, 1.0)) * fast::clamp(_1576, 0.0, 1.0)));
                float3 _3534 = abs(_1603 - _1749);
                float3 _6478;
                if ((_6367.z < 0.0719999969005584716796875) && (fast::max(_3534.x, fast::max(_3534.y, _3534.z)) > (0.04500000178813934326171875 + _6367.z)))
                {
                    uint2 _3549 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _3573 = vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_3549.x), float(_3549.y)) * 4.0)), level(0.0));
                    float3 _3599 = abs(imageB.sample(linearClamp, (((float2(_1285) + _3573.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz - _1749);
                    float4 _3635 = imageA.sample(linearClamp, (((float2(_1285) + _3573.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                    float3 _3639 = abs(float3(_3635.x, _3635.y, _3635.z) - _1749);
                    float _1642 = fast::clamp(((fast::min(fast::max(_3599.x, fast::max(_3599.y, _3599.z)), fast::max(_3639.x, fast::max(_3639.y, _3639.z))) - 0.02999999932944774627685546875) - _6367.z) * 20.0, 0.0, 1.0);
                    float3 _6479;
                    if (_1642 > 0.0)
                    {
                        int2 _1650 = int2(_1285);
                        float3 _3678 = imageA.read(uint2(_1650), 0).xyz;
                        float3 _3682 = imageB.read(uint2(_1650), 0).xyz;
                        int2 _3708 = clamp(_1650 + int2(1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _3712 = imageA.read(uint2(_3708), 0).xyz;
                        float3 _3716 = imageB.read(uint2(_3708), 0).xyz;
                        float3 _3761 = abs(_3712 - _3716);
                        float _3769 = _3761.x;
                        float _3771 = _3761.y;
                        float _3773 = _3761.z;
                        float3 _3776 = abs(_3678 - _3712);
                        float _3784 = _3776.x;
                        float _3786 = _3776.y;
                        float _3788 = _3776.z;
                        float3 _3791 = abs(_3682 - _3716);
                        float _3799 = _3791.x;
                        float _3801 = _3791.y;
                        float _3803 = _3791.z;
                        float3 _3806 = abs((_3678 - _3712) - (_3682 - _3716));
                        float _3814 = _3806.x;
                        float _3816 = _3806.y;
                        float _3818 = _3806.z;
                        int2 _6813 = clamp(_1650 + int2(-1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6816 = imageA.read(uint2(_6813), 0).xyz;
                        float3 _6819 = imageB.read(uint2(_6813), 0).xyz;
                        _3761 = abs(_6816 - _6819);
                        float _6823 = _3761.x;
                        float _6825 = _3761.y;
                        float _6827 = _3761.z;
                        _3776 = abs(_3678 - _6816);
                        float _6837 = _3776.x;
                        float _6839 = _3776.y;
                        float _6841 = _3776.z;
                        _3791 = abs(_3682 - _6819);
                        float _6847 = _3791.x;
                        float _6849 = _3791.y;
                        float _6851 = _3791.z;
                        _3806 = abs((_3678 - _6816) - (_3682 - _6819));
                        float _6860 = _3806.x;
                        float _6862 = _3806.y;
                        float _6864 = _3806.z;
                        int2 _6896 = clamp(_1650 + int2(0, 1), int2(0), int2(_164.size) - int2(1));
                        float3 _6899 = imageA.read(uint2(_6896), 0).xyz;
                        float3 _6902 = imageB.read(uint2(_6896), 0).xyz;
                        _3761 = abs(_6899 - _6902);
                        float _6906 = _3761.x;
                        float _6908 = _3761.y;
                        float _6910 = _3761.z;
                        _3776 = abs(_3678 - _6899);
                        float _6920 = _3776.x;
                        float _6922 = _3776.y;
                        float _6924 = _3776.z;
                        _3791 = abs(_3682 - _6902);
                        float _6930 = _3791.x;
                        float _6932 = _3791.y;
                        float _6934 = _3791.z;
                        _3806 = abs((_3678 - _6899) - (_3682 - _6902));
                        float _6943 = _3806.x;
                        float _6945 = _3806.y;
                        float _6947 = _3806.z;
                        int2 _6979 = clamp(_1650 + int2(0, -1), int2(0), int2(_164.size) - int2(1));
                        float3 _6982 = imageA.read(uint2(_6979), 0).xyz;
                        float3 _6985 = imageB.read(uint2(_6979), 0).xyz;
                        _3761 = abs(_6982 - _6985);
                        _3776 = abs(_3678 - _6982);
                        _3791 = abs(_3682 - _6985);
                        _3806 = abs((_3678 - _6982) - (_3682 - _6985));
                        float _7037 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_3784, fast::max(_3786, _3788)), fast::max(_3799, fast::max(_3801, _3803))) - (1.39999997615814208984375 * fast::max(_3814, fast::max(_3816, _3818)))) - (0.64999997615814208984375 * _6367.z)), (fast::min(fast::max(_6837, fast::max(_6839, _6841)), fast::max(_6847, fast::max(_6849, _6851))) - (1.39999997615814208984375 * fast::max(_6860, fast::max(_6862, _6864)))) - (0.64999997615814208984375 * _6367.z)), (fast::min(fast::max(_6920, fast::max(_6922, _6924)), fast::max(_6930, fast::max(_6932, _6934))) - (1.39999997615814208984375 * fast::max(_6943, fast::max(_6945, _6947)))) - (0.64999997615814208984375 * _6367.z)), (fast::min(fast::max(_3776.x, fast::max(_3776.y, _3776.z)), fast::max(_3791.x, fast::max(_3791.y, _3791.z))) - (1.39999997615814208984375 * fast::max(_3806.x, fast::max(_3806.y, _3806.z)))) - (0.64999997615814208984375 * _6367.z));
                        _6479 = mix(_1603, _1749, float3(_1642 * (fast::clamp((_7037 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_3769, fast::max(_3771, _3773))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_6823, fast::max(_6825, _6827))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_6906, fast::max(_6908, _6910))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_3761.x, fast::max(_3761.y, _3761.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
                    }
                    else
                    {
                        _6479 = _1603;
                    }
                    _6478 = _6479;
                }
                else
                {
                    _6478 = _1603;
                }
                _6480 = float4(_6478, 1.0);
                break;
            } while(false);
            outputImage.write(_6480, uint2(_1285));
        }
        if ((_164.passValue & 4u) == 0u) {
            PHASE = _164.weights[0].xy;
            float4 _6534;
            do
            {
                float4 _3864 = imageA.read(uint2(_1285), 0);
                uint2 _4052 = uint2(vectors.get_width(), vectors.get_height());
                if (all(vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_4052.x), float(_4052.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_3864.xyz == imageB.read(uint2(_1285), 0).xyz))
                {
                    _6534 = float4(_3864.xyz, 1.0);
                    break;
                }
                float2 _4107 = float2(_1285);
                uint2 _4408 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4248 = _4107 + (vectors.sample(linearClamp, ((_4107 + float2(0.5)) / (float2(float(_4408.x), float(_4408.y)) * 4.0)), level(0.0)).zw * PHASE.x);
                uint2 _4446 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4470 = vectors.sample(linearClamp, ((_4248 + float2(0.5)) / (float2(float(_4446.x), float(_4446.y)) * 4.0)), level(0.0));
                float2 _4445 = float2(_4470.x, _4470.y);
                float2 _4256 = _4107 - (_4445 * PHASE.x);
                uint2 _4484 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4508 = vectors.sample(linearClamp, ((_4256 + float2(0.5)) / (float2(float(_4484.x), float(_4484.y)) * 4.0)), level(0.0));
                float2 _4263 = _4107 - (float2(_4508.x, _4508.y) * PHASE.x);
                uint2 _4522 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4546 = vectors.sample(linearClamp, ((_4263 + float2(0.5)) / (float2(float(_4522.x), float(_4522.y)) * 4.0)), level(0.0));
                float2 _4521 = float2(_4546.x, _4546.y);
                float2 _4269 = _4248 - _4256;
                float2 _4276 = (_4263 + (_4521 * PHASE.x)) - _4107;
                float2 _6481;
                float2 _6482;
                if (((!(any(_4248 < float2(0.0)) || any(_4248 > (float2(_164.size) - float2(1.0))))) && (length(_4248 - _4107) > (length(_4263 - _4107) + 1.0))) && (dot(_4269, _4269) <= (dot(_4276, _4276) + 1.0)))
                {
                    _6482 = _4445;
                    _6481 = _4248;
                }
                else
                {
                    _6482 = _4521;
                    _6481 = _4263;
                }
                float2 _4306 = _6481 + _6482;
                uint2 _4574 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4313 = fract(_6481);
                float2 _4333 = _6481 + (((_4313 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6481 - _4107), 0.0, 1.0))) * (float2(1.0) - _4313)) * ((_4313 * 2.0) - float2(1.0)));
                float2 _4348 = _4107 + ((_4107 - _4333) * (PHASE.y / PHASE.x));
                float4 _4620 = imageA.sample(linearClamp, ((_4333 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _4623 = float3(_4620.x, _4620.y, _4620.z);
                float3 _4649 = abs(_4623 - imageB.sample(linearClamp, ((_4306 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                float4 _4384 = float4(fast::max(_4649.x, fast::max(_4649.y, _4649.z)), fast::min(length(_6482 + vectors.sample(linearClamp, ((_4306 + float2(0.5)) / (float2(float(_4574.x), float(_4574.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_6482))), 4.0), fast::min(length((_6481 + (_6482 * PHASE.x)) - _4107), 4.0), fast::min(length(_6482) * 0.0625, 4.0));
                float4 _6275 = float4(float(any(_4306 < float2(0.0)) || any(_4306 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6481 < float2(0.0)) || any(_6481 > (float2(_164.size) - float2(1.0)))));
                float2 _4110 = float2(_1285);
                uint2 _4900 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4924 = vectors.sample(linearClamp, ((_4110 + float2(0.5)) / (float2(float(_4900.x), float(_4900.y)) * 4.0)), level(0.0));
                float2 _4740 = _4110 + (float2(_4924.x, _4924.y) * PHASE.y);
                uint2 _4938 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4937 = vectors.sample(linearClamp, ((_4740 + float2(0.5)) / (float2(float(_4938.x), float(_4938.y)) * 4.0)), level(0.0)).zw;
                float2 _4748 = _4110 - (_4937 * PHASE.y);
                uint2 _4976 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4755 = _4110 - (vectors.sample(linearClamp, ((_4748 + float2(0.5)) / (float2(float(_4976.x), float(_4976.y)) * 4.0)), level(0.0)).zw * PHASE.y);
                uint2 _5014 = uint2(vectors.get_width(), vectors.get_height());
                float2 _5013 = vectors.sample(linearClamp, ((_4755 + float2(0.5)) / (float2(float(_5014.x), float(_5014.y)) * 4.0)), level(0.0)).zw;
                float2 _4761 = _4740 - _4748;
                float2 _4768 = (_4755 + (_5013 * PHASE.y)) - _4110;
                float2 _6483;
                float2 _6484;
                if (((!(any(_4740 < float2(0.0)) || any(_4740 > (float2(_164.size) - float2(1.0))))) && (length(_4740 - _4110) > (length(_4755 - _4110) + 1.0))) && (dot(_4761, _4761) <= (dot(_4768, _4768) + 1.0)))
                {
                    _6484 = _4937;
                    _6483 = _4740;
                }
                else
                {
                    _6484 = _5013;
                    _6483 = _4755;
                }
                float2 _4798 = _6483 + _6484;
                uint2 _5066 = uint2(vectors.get_width(), vectors.get_height());
                float4 _5090 = vectors.sample(linearClamp, ((_4798 + float2(0.5)) / (float2(float(_5066.x), float(_5066.y)) * 4.0)), level(0.0));
                float2 _4805 = fract(_6483);
                float2 _4825 = _6483 + (((_4805 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6483 - _4110), 0.0, 1.0))) * (float2(1.0) - _4805)) * ((_4805 * 2.0) - float2(1.0)));
                float2 _4840 = _4110 + ((_4110 - _4825) * (PHASE.x / PHASE.y));
                float3 _5115 = imageB.sample(linearClamp, ((_4825 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _5137 = imageA.sample(linearClamp, ((_4798 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _5141 = abs(_5115 - float3(_5137.x, _5137.y, _5137.z));
                float4 _4876 = float4(fast::max(_5141.x, fast::max(_5141.y, _5141.z)), fast::min(length(_6484 + float2(_5090.x, _5090.y)) / (1.0 + (0.100000001490116119384765625 * length(_6484))), 4.0), fast::min(length((_6483 + (_6484 * PHASE.y)) - _4110), 4.0), fast::min(length(_6484) * 0.0625, 4.0));
                float3 _4115 = imageA.read(uint2(_1285), 0).xyz;
                float3 _4119 = imageB.read(uint2(_1285), 0).xyz;
                float3 _5184 = abs(_4115 - _4119);
                float4 _6226 = _4384;
                float4 _6227 = _6275;
                float4 _6241 = _4876;
                float4 _6242 = float4(float(any(_4798 < float2(0.0)) || any(_4798 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6483 < float2(0.0)) || any(_6483 > (float2(_164.size) - float2(1.0)))));
                float3 _5383 = imageB.sample(linearClamp, ((_4348 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _5405 = imageA.sample(linearClamp, ((_4840 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _5408 = float3(_5405.x, _5405.y, _5405.z);
                float3 _5409 = abs(_4623 - _5115);
                float _5423 = fast::max(_5409.x, fast::max(_5409.y, _5409.z));
                float3 _5438 = abs(_4623 - _5383);
                float _5257 = ((_6227.w > 0.0) || (any(_4348 < float2(0.0)) || any(_4348 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_5438.x, fast::max(_5438.y, _5438.z));
                float3 _5467 = abs(_5115 - _5408);
                float _5269 = ((_6242.w > 0.0) || (any(_4840 < float2(0.0)) || any(_4840 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_5467.x, fast::max(_5467.y, _5467.z));
                float _5285 = fast::clamp((16.0 * fast::min(fast::max(_5184.x, fast::max(_5184.y, _5184.z)), fast::min(_5257, _5269))) - 0.25, 0.0, 1.0);
                float3 _5311 = mix(_4623, _5408, float3((fast::clamp(16.0 * (fast::min(_5257, _5423) - _5269), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _5269), 0.0, 1.0)) * (1.0 - (_5285 * fast::clamp((0.25 * _6241.z) - 0.25, 0.0, 1.0)))));
                float3 _5318 = mix(_5115, _5383, float3((fast::clamp(16.0 * (fast::min(_5269, _5423) - _5257), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _5257), 0.0, 1.0)) * (1.0 - (_5285 * fast::clamp((0.25 * _6226.z) - 0.25, 0.0, 1.0)))));
                float3 _5514 = abs(_5311 - _5383);
                float3 _5529 = abs(_5318 - _5408);
                float3 _5544 = abs(_5311 - _5318);
                float _5337 = 0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_5544.x, fast::max(_5544.y, _5544.z)), 0.0, 1.0));
                float3 _5346 = mix(_5311, _5383, float3((_5257 < 1.0) ? _5337 : 0.0));
                float3 _5356 = mix(_5318, _5408, float3((_5269 < 1.0) ? _5337 : 0.0));
                _6275 = _6275;
                float3 _4136 = (_4115 * PHASE.y) + (_4119 * PHASE.x);
                float3 _5559 = abs(_5346 - _5356);
                float3 _5574 = abs(_4115 - _4119);
                _6275.y = fast::max(_5559.x, fast::max(_5559.y, _5559.z));
                _6275.z = fast::max(_5574.x, fast::max(_5574.y, _5574.z));
                bool _6488;
                do
                {
                    if (_6275.z <= 0.0040000001899898052215576171875)
                    {
                        float3 _5591 = (_4115 + _4119) * 0.5;
                        float _5623 = fast::max(_5591.x, fast::max(_5591.y, _5591.z));
                        if ((_5623 >= 0.875) && ((_5623 - fast::min(_5591.x, fast::min(_5591.y, _5591.z))) >= 0.60000002384185791015625))
                        {
                            uint2 _5667 = uint2(vectors.get_width(), vectors.get_height());
                            float4 _5691 = vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_5667.x), float(_5667.y)) * 4.0)), level(0.0));
                            float3 _5717 = abs(_4115 - imageB.sample(linearClamp, (((float2(_1285) + _5691.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                            float4 _5753 = imageA.sample(linearClamp, (((float2(_1285) + _5691.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                            float3 _5757 = abs(_4119 - float3(_5753.x, _5753.y, _5753.z));
                            _6488 = fast::max(fast::max(_5717.x, fast::max(_5717.y, _5717.z)), fast::max(_5757.x, fast::max(_5757.y, _5757.z))) > 0.119999997317790985107421875;
                            break;
                        }
                    }
                    _6488 = false;
                    break;
                } while(false);
                float3 _6503;
                float3 _6521;
                if (_6488)
                {
                    _6521 = _4136;
                    _6503 = _4136;
                }
                else
                {
                    _6521 = _5356;
                    _6503 = _5346;
                }
                float3 _5786 = abs(_4115 - _4119);
                float3 _6502;
                float3 _6520;
                if (all(fast::min(_4115, _4119) >= float3(0.85000002384185791015625)) && (fast::max(_5786.x, fast::max(_5786.y, _5786.z)) < 0.125))
                {
                    int2 _4173 = int2(_1285);
                    int2 _4175 = _4173 + int2(1, 0);
                    bool _6489;
                    do
                    {
                        if (any(_4175 < int2(0)) || any(_4175 >= int2(_164.size)))
                        {
                            _6489 = false;
                            break;
                        }
                        _6489 = all(fast::min(imageA.read(uint2(_4175), 0).xyz, imageB.read(uint2(_4175), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4178 = _4173 - int2(1, 0);
                    bool _6490;
                    do
                    {
                        if (any(_4178 < int2(0)) || any(_4178 >= int2(_164.size)))
                        {
                            _6490 = false;
                            break;
                        }
                        _6490 = all(fast::min(imageA.read(uint2(_4178), 0).xyz, imageB.read(uint2(_4178), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4182 = _4173 + int2(0, 1);
                    bool _6491;
                    do
                    {
                        if (any(_4182 < int2(0)) || any(_4182 >= int2(_164.size)))
                        {
                            _6491 = false;
                            break;
                        }
                        _6491 = all(fast::min(imageA.read(uint2(_4182), 0).xyz, imageB.read(uint2(_4182), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4186 = _4173 - int2(0, 1);
                    bool _6492;
                    do
                    {
                        if (any(_4186 < int2(0)) || any(_4186 >= int2(_164.size)))
                        {
                            _6492 = false;
                            break;
                        }
                        _6492 = all(fast::min(imageA.read(uint2(_4186), 0).xyz, imageB.read(uint2(_4186), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    float3 _6506;
                    float3 _6524;
                    if (((_6489 || _6490) || _6491) || _6492)
                    {
                        _6275.w = 1.0;
                        _6275.y = 0.0;
                        _6524 = _4136;
                        _6506 = _4136;
                    }
                    else
                    {
                        _6524 = _6521;
                        _6506 = _6503;
                    }
                    _6520 = _6524;
                    _6502 = _6506;
                }
                else
                {
                    _6520 = _6521;
                    _6502 = _6503;
                }
                float4 _6256 = _4384;
                float4 _6257 = _6275;
                float4 _6266 = _4876;
                float2 _3825 = float2(fast::max(_5514.x, fast::max(_5514.y, _5514.z)), fast::max(_5529.x, fast::max(_5529.y, _5529.z)));
                float _3906 = _3825.y - _3825.x;
                float _3963 = fast::max(fast::max(_6256.z, _6266.z), 0.25 * length((((_4348 - float2(_1285)) * PHASE.x) + ((_4840 - float2(_1285)) * PHASE.y)) * 2.0));
                float _3968 = fast::min(_3825.x, _3825.y);
                float3 _3990 = mix(((_6502 * PHASE.y) + (_6520 * PHASE.x)) + ((_6502 - _6520) * (0.3499999940395355224609375 * ((fast::clamp(4.0 * _3906, -1.0, 1.0) + (_3906 / ((_3825.x + _3825.y) + 0.039999999105930328369140625))) * fast::min(PHASE.x, PHASE.y)))), _4136, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _3963) + (2.0 * _3968)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _3968, 0.0, 1.0)) * fast::clamp(_3963, 0.0, 1.0)));
                float3 _5921 = abs(_3990 - _4136);
                float3 _6532;
                if ((_6257.z < 0.0719999969005584716796875) && (fast::max(_5921.x, fast::max(_5921.y, _5921.z)) > (0.04500000178813934326171875 + _6257.z)))
                {
                    uint2 _5936 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _5960 = vectors.sample(linearClamp, ((float2(_1285) + float2(0.5)) / (float2(float(_5936.x), float(_5936.y)) * 4.0)), level(0.0));
                    float3 _5986 = abs(imageB.sample(linearClamp, (((float2(_1285) + _5960.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz - _4136);
                    float4 _6022 = imageA.sample(linearClamp, (((float2(_1285) + _5960.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                    float3 _6026 = abs(float3(_6022.x, _6022.y, _6022.z) - _4136);
                    float _4029 = fast::clamp(((fast::min(fast::max(_5986.x, fast::max(_5986.y, _5986.z)), fast::max(_6026.x, fast::max(_6026.y, _6026.z))) - 0.02999999932944774627685546875) - _6257.z) * 20.0, 0.0, 1.0);
                    float3 _6533;
                    if (_4029 > 0.0)
                    {
                        int2 _4037 = int2(_1285);
                        float3 _6065 = imageA.read(uint2(_4037), 0).xyz;
                        float3 _6069 = imageB.read(uint2(_4037), 0).xyz;
                        int2 _6095 = clamp(_4037 + int2(1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6099 = imageA.read(uint2(_6095), 0).xyz;
                        float3 _6103 = imageB.read(uint2(_6095), 0).xyz;
                        float3 _6148 = abs(_6099 - _6103);
                        float _6156 = _6148.x;
                        float _6158 = _6148.y;
                        float _6160 = _6148.z;
                        float3 _6163 = abs(_6065 - _6099);
                        float _6171 = _6163.x;
                        float _6173 = _6163.y;
                        float _6175 = _6163.z;
                        float3 _6178 = abs(_6069 - _6103);
                        float _6186 = _6178.x;
                        float _6188 = _6178.y;
                        float _6190 = _6178.z;
                        float3 _6193 = abs((_6065 - _6099) - (_6069 - _6103));
                        float _6201 = _6193.x;
                        float _6203 = _6193.y;
                        float _6205 = _6193.z;
                        int2 _6564 = clamp(_4037 + int2(-1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6567 = imageA.read(uint2(_6564), 0).xyz;
                        float3 _6570 = imageB.read(uint2(_6564), 0).xyz;
                        _6148 = abs(_6567 - _6570);
                        float _6574 = _6148.x;
                        float _6576 = _6148.y;
                        float _6578 = _6148.z;
                        _6163 = abs(_6065 - _6567);
                        float _6588 = _6163.x;
                        float _6590 = _6163.y;
                        float _6592 = _6163.z;
                        _6178 = abs(_6069 - _6570);
                        float _6598 = _6178.x;
                        float _6600 = _6178.y;
                        float _6602 = _6178.z;
                        _6193 = abs((_6065 - _6567) - (_6069 - _6570));
                        float _6611 = _6193.x;
                        float _6613 = _6193.y;
                        float _6615 = _6193.z;
                        int2 _6647 = clamp(_4037 + int2(0, 1), int2(0), int2(_164.size) - int2(1));
                        float3 _6650 = imageA.read(uint2(_6647), 0).xyz;
                        float3 _6653 = imageB.read(uint2(_6647), 0).xyz;
                        _6148 = abs(_6650 - _6653);
                        float _6657 = _6148.x;
                        float _6659 = _6148.y;
                        float _6661 = _6148.z;
                        _6163 = abs(_6065 - _6650);
                        float _6671 = _6163.x;
                        float _6673 = _6163.y;
                        float _6675 = _6163.z;
                        _6178 = abs(_6069 - _6653);
                        float _6681 = _6178.x;
                        float _6683 = _6178.y;
                        float _6685 = _6178.z;
                        _6193 = abs((_6065 - _6650) - (_6069 - _6653));
                        float _6694 = _6193.x;
                        float _6696 = _6193.y;
                        float _6698 = _6193.z;
                        int2 _6730 = clamp(_4037 + int2(0, -1), int2(0), int2(_164.size) - int2(1));
                        float3 _6733 = imageA.read(uint2(_6730), 0).xyz;
                        float3 _6736 = imageB.read(uint2(_6730), 0).xyz;
                        _6148 = abs(_6733 - _6736);
                        _6163 = abs(_6065 - _6733);
                        _6178 = abs(_6069 - _6736);
                        _6193 = abs((_6065 - _6733) - (_6069 - _6736));
                        float _6788 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_6171, fast::max(_6173, _6175)), fast::max(_6186, fast::max(_6188, _6190))) - (1.39999997615814208984375 * fast::max(_6201, fast::max(_6203, _6205)))) - (0.64999997615814208984375 * _6257.z)), (fast::min(fast::max(_6588, fast::max(_6590, _6592)), fast::max(_6598, fast::max(_6600, _6602))) - (1.39999997615814208984375 * fast::max(_6611, fast::max(_6613, _6615)))) - (0.64999997615814208984375 * _6257.z)), (fast::min(fast::max(_6671, fast::max(_6673, _6675)), fast::max(_6681, fast::max(_6683, _6685))) - (1.39999997615814208984375 * fast::max(_6694, fast::max(_6696, _6698)))) - (0.64999997615814208984375 * _6257.z)), (fast::min(fast::max(_6163.x, fast::max(_6163.y, _6163.z)), fast::max(_6178.x, fast::max(_6178.y, _6178.z))) - (1.39999997615814208984375 * fast::max(_6193.x, fast::max(_6193.y, _6193.z)))) - (0.64999997615814208984375 * _6257.z));
                        _6533 = mix(_3990, _4136, float3(_4029 * (fast::clamp((_6788 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_6156, fast::max(_6158, _6160))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_6574, fast::max(_6576, _6578))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_6657, fast::max(_6659, _6661))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_6148.x, fast::max(_6148.y, _6148.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
                    }
                    else
                    {
                        _6533 = _3990;
                    }
                    _6532 = _6533;
                }
                else
                {
                    _6532 = _3990;
                }
                _6534 = float4(_6532, 1.0);
                break;
            } while(false);
            mirroredImage.write(_6534, uint2(_1285));
            break;
        }
    } while(false);
}

