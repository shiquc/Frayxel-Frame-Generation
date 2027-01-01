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
    uint2 _1322 = uint2(gl_GlobalInvocationID.xy);
    do
    {
        if (any(_1322 >= _164.size))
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
        uint2 _1462 = uint2(vectors.get_width(), vectors.get_height());
        if (vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_1462.x), float(_1462.y)) * 4.0)), level(0.0)).x >= 16384.0)
        {
            float3 _1398 = imageA.read(uint2(_1322), 0).xyz;
            float3 _1402 = imageB.read(uint2(_1322), 0).xyz;
            if ((_164.passValue & 2u) == 0u) outputImage.write(float4(select(_1402, _1398, bool3(_164.weights[30].y <= 0.5)), 1.0), uint2(_1322));
            if ((_164.passValue & 4u) == 0u) mirroredImage.write(float4(select(_1402, _1398, bool3(_164.weights[0].x <= 0.5)), 1.0), uint2(_1322));
            break;
        }
        float2 PHASE = _164.weights[30].yz;
        if ((_164.passValue & 2u) == 0u) {
            float4 _6591;
            do
            {
                float4 _1530 = imageA.read(uint2(_1322), 0);
                uint2 _1718 = uint2(vectors.get_width(), vectors.get_height());
                if (all(vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_1718.x), float(_1718.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_1530.xyz == imageB.read(uint2(_1322), 0).xyz))
                {
                    _6591 = float4(_1530.xyz, 1.0);
                    break;
                }
                float2 _1773 = float2(_1322);
                uint2 _2074 = uint2(vectors.get_width(), vectors.get_height());
                float2 _1914 = _1773 + (vectors.sample(linearClamp, ((_1773 + float2(0.5)) / (float2(float(_2074.x), float(_2074.y)) * 4.0)), level(0.0)).zw * PHASE.x);
                uint2 _2112 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2136 = vectors.sample(linearClamp, ((_1914 + float2(0.5)) / (float2(float(_2112.x), float(_2112.y)) * 4.0)), level(0.0));
                float2 _2111 = float2(_2136.x, _2136.y);
                float2 _1922 = _1773 - (_2111 * PHASE.x);
                uint2 _2150 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2174 = vectors.sample(linearClamp, ((_1922 + float2(0.5)) / (float2(float(_2150.x), float(_2150.y)) * 4.0)), level(0.0));
                float2 _1929 = _1773 - (float2(_2174.x, _2174.y) * PHASE.x);
                uint2 _2188 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2212 = vectors.sample(linearClamp, ((_1929 + float2(0.5)) / (float2(float(_2188.x), float(_2188.y)) * 4.0)), level(0.0));
                float2 _2187 = float2(_2212.x, _2212.y);
                float2 _1935 = _1914 - _1922;
                float2 _1942 = (_1929 + (_2187 * PHASE.x)) - _1773;
                float2 _6538;
                float2 _6539;
                if (((!(any(_1914 < float2(0.0)) || any(_1914 > (float2(_164.size) - float2(1.0))))) && (length(_1914 - _1773) > (length(_1929 - _1773) + 1.0))) && (dot(_1935, _1935) <= (dot(_1942, _1942) + 1.0)))
                {
                    _6539 = _2111;
                    _6538 = _1914;
                }
                else
                {
                    _6539 = _2187;
                    _6538 = _1929;
                }
                float2 _1972 = _6538 + _6539;
                uint2 _2240 = uint2(vectors.get_width(), vectors.get_height());
                float2 _1979 = fract(_6538);
                float2 _1999 = _6538 + (((_1979 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6538 - _1773), 0.0, 1.0))) * (float2(1.0) - _1979)) * ((_1979 * 2.0) - float2(1.0)));
                float2 _2014 = _1773 + ((_1773 - _1999) * (PHASE.y / PHASE.x));
                float4 _2286 = imageA.sample(linearClamp, ((_1999 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _2289 = float3(_2286.x, _2286.y, _2286.z);
                float3 _2315 = abs(_2289 - imageB.sample(linearClamp, ((_1972 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                float4 _2050 = float4(fast::max(_2315.x, fast::max(_2315.y, _2315.z)), fast::min(length(_6539 + vectors.sample(linearClamp, ((_1972 + float2(0.5)) / (float2(float(_2240.x), float(_2240.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_6539))), 4.0), fast::min(length((_6538 + (_6539 * PHASE.x)) - _1773), 4.0), fast::min(length(_6539) * 0.0625, 4.0));
                float4 _6495 = float4(float(any(_1972 < float2(0.0)) || any(_1972 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6538 < float2(0.0)) || any(_6538 > (float2(_164.size) - float2(1.0)))));
                float2 _1776 = float2(_1322);
                uint2 _2566 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2590 = vectors.sample(linearClamp, ((_1776 + float2(0.5)) / (float2(float(_2566.x), float(_2566.y)) * 4.0)), level(0.0));
                float2 _2406 = _1776 + (float2(_2590.x, _2590.y) * PHASE.y);
                uint2 _2604 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2603 = vectors.sample(linearClamp, ((_2406 + float2(0.5)) / (float2(float(_2604.x), float(_2604.y)) * 4.0)), level(0.0)).zw;
                float2 _2414 = _1776 - (_2603 * PHASE.y);
                uint2 _2642 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2421 = _1776 - (vectors.sample(linearClamp, ((_2414 + float2(0.5)) / (float2(float(_2642.x), float(_2642.y)) * 4.0)), level(0.0)).zw * PHASE.y);
                uint2 _2680 = uint2(vectors.get_width(), vectors.get_height());
                float2 _2679 = vectors.sample(linearClamp, ((_2421 + float2(0.5)) / (float2(float(_2680.x), float(_2680.y)) * 4.0)), level(0.0)).zw;
                float2 _2427 = _2406 - _2414;
                float2 _2434 = (_2421 + (_2679 * PHASE.y)) - _1776;
                float2 _6540;
                float2 _6541;
                if (((!(any(_2406 < float2(0.0)) || any(_2406 > (float2(_164.size) - float2(1.0))))) && (length(_2406 - _1776) > (length(_2421 - _1776) + 1.0))) && (dot(_2427, _2427) <= (dot(_2434, _2434) + 1.0)))
                {
                    _6541 = _2603;
                    _6540 = _2406;
                }
                else
                {
                    _6541 = _2679;
                    _6540 = _2421;
                }
                float2 _2464 = _6540 + _6541;
                uint2 _2732 = uint2(vectors.get_width(), vectors.get_height());
                float4 _2756 = vectors.sample(linearClamp, ((_2464 + float2(0.5)) / (float2(float(_2732.x), float(_2732.y)) * 4.0)), level(0.0));
                float2 _2471 = fract(_6540);
                float2 _2491 = _6540 + (((_2471 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6540 - _1776), 0.0, 1.0))) * (float2(1.0) - _2471)) * ((_2471 * 2.0) - float2(1.0)));
                float2 _2506 = _1776 + ((_1776 - _2491) * (PHASE.x / PHASE.y));
                float3 _2781 = imageB.sample(linearClamp, ((_2491 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _2803 = imageA.sample(linearClamp, ((_2464 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _2807 = abs(_2781 - float3(_2803.x, _2803.y, _2803.z));
                float4 _2542 = float4(fast::max(_2807.x, fast::max(_2807.y, _2807.z)), fast::min(length(_6541 + float2(_2756.x, _2756.y)) / (1.0 + (0.100000001490116119384765625 * length(_6541))), 4.0), fast::min(length((_6540 + (_6541 * PHASE.y)) - _1776), 4.0), fast::min(length(_6541) * 0.0625, 4.0));
                float3 _1781 = imageA.read(uint2(_1322), 0).xyz;
                float3 _1785 = imageB.read(uint2(_1322), 0).xyz;
                float3 _2850 = abs(_1781 - _1785);
                float4 _6447 = _2050;
                float4 _6448 = _6495;
                float4 _6462 = _2542;
                float4 _6463 = float4(float(any(_2464 < float2(0.0)) || any(_2464 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6540 < float2(0.0)) || any(_6540 > (float2(_164.size) - float2(1.0)))));
                float3 _3058 = imageB.sample(linearClamp, ((_2014 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _3080 = imageA.sample(linearClamp, ((_2506 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _3083 = float3(_3080.x, _3080.y, _3080.z);
                float3 _3084 = abs(_2289 - _2781);
                float _3098 = fast::max(_3084.x, fast::max(_3084.y, _3084.z));
                float3 _3113 = abs(_2289 - _3058);
                float _2923 = ((_6448.w > 0.0) || (any(_2014 < float2(0.0)) || any(_2014 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_3113.x, fast::max(_3113.y, _3113.z));
                float3 _3142 = abs(_2781 - _3083);
                float _2935 = ((_6463.w > 0.0) || (any(_2506 < float2(0.0)) || any(_2506 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_3142.x, fast::max(_3142.y, _3142.z));
                float _2951 = fast::clamp((16.0 * fast::min(fast::max(_2850.x, fast::max(_2850.y, _2850.z)), fast::min(_2923, _2935))) - 0.25, 0.0, 1.0);
                float3 _2977 = mix(_2289, _3083, float3(((fast::clamp(16.0 * (fast::min(_2923, _3098) - _2935), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2935), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0)) * (1.0 - (_2951 * fast::clamp((0.25 * _6462.z) - 0.25, 0.0, 1.0)))));
                float3 _2984 = mix(_2781, _3058, float3(((fast::clamp(16.0 * (fast::min(_2935, _3098) - _2923), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2923), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0)) * (1.0 - (_2951 * fast::clamp((0.25 * _6447.z) - 0.25, 0.0, 1.0)))));
                float3 _3209 = abs(_2977 - _3058);
                float3 _3224 = abs(_2984 - _3083);
                float3 _3239 = abs(_2977 - _2984);
                float _3012 = (0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_3239.x, fast::max(_3239.y, _3239.z)), 0.0, 1.0))) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0);
                float3 _3021 = mix(_2977, _3058, float3((_2923 < 1.0) ? _3012 : 0.0));
                float3 _3031 = mix(_2984, _3083, float3((_2935 < 1.0) ? _3012 : 0.0));
                _6495 = _6495;
                float3 _1802 = (_1781 * PHASE.y) + (_1785 * PHASE.x);
                float3 _3254 = abs(_3021 - _3031);
                float3 _3269 = abs(_1781 - _1785);
                _6495.y = fast::max(_3254.x, fast::max(_3254.y, _3254.z));
                _6495.z = fast::max(_3269.x, fast::max(_3269.y, _3269.z));
                bool _6545;
                do
                {
                    if (_6495.z <= 0.0040000001899898052215576171875)
                    {
                        float3 _3286 = (_1781 + _1785) * 0.5;
                        float _3318 = fast::max(_3286.x, fast::max(_3286.y, _3286.z));
                        if ((_3318 >= 0.875) && ((_3318 - fast::min(_3286.x, fast::min(_3286.y, _3286.z))) >= 0.60000002384185791015625))
                        {
                            uint2 _3362 = uint2(vectors.get_width(), vectors.get_height());
                            float4 _3386 = vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_3362.x), float(_3362.y)) * 4.0)), level(0.0));
                            float3 _3412 = abs(_1781 - imageB.sample(linearClamp, (((float2(_1322) + _3386.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                            float4 _3448 = imageA.sample(linearClamp, (((float2(_1322) + _3386.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                            float3 _3452 = abs(_1785 - float3(_3448.x, _3448.y, _3448.z));
                            _6545 = fast::max(fast::max(_3412.x, fast::max(_3412.y, _3412.z)), fast::max(_3452.x, fast::max(_3452.y, _3452.z))) > 0.119999997317790985107421875;
                            break;
                        }
                    }
                    _6545 = false;
                    break;
                } while(false);
                float3 _6560;
                float3 _6578;
                if (_6545)
                {
                    _6578 = _1802;
                    _6560 = _1802;
                }
                else
                {
                    _6578 = _3031;
                    _6560 = _3021;
                }
                float3 _3481 = abs(_1781 - _1785);
                float3 _6559;
                float3 _6577;
                if (all(fast::min(_1781, _1785) >= float3(0.85000002384185791015625)) && (fast::max(_3481.x, fast::max(_3481.y, _3481.z)) < 0.125))
                {
                    int2 _1839 = int2(_1322);
                    int2 _1841 = _1839 + int2(1, 0);
                    bool _6546;
                    do
                    {
                        if (any(_1841 < int2(0)) || any(_1841 >= int2(_164.size)))
                        {
                            _6546 = false;
                            break;
                        }
                        _6546 = all(fast::min(imageA.read(uint2(_1841), 0).xyz, imageB.read(uint2(_1841), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1844 = _1839 - int2(1, 0);
                    bool _6547;
                    do
                    {
                        if (any(_1844 < int2(0)) || any(_1844 >= int2(_164.size)))
                        {
                            _6547 = false;
                            break;
                        }
                        _6547 = all(fast::min(imageA.read(uint2(_1844), 0).xyz, imageB.read(uint2(_1844), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1848 = _1839 + int2(0, 1);
                    bool _6548;
                    do
                    {
                        if (any(_1848 < int2(0)) || any(_1848 >= int2(_164.size)))
                        {
                            _6548 = false;
                            break;
                        }
                        _6548 = all(fast::min(imageA.read(uint2(_1848), 0).xyz, imageB.read(uint2(_1848), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _1852 = _1839 - int2(0, 1);
                    bool _6549;
                    do
                    {
                        if (any(_1852 < int2(0)) || any(_1852 >= int2(_164.size)))
                        {
                            _6549 = false;
                            break;
                        }
                        _6549 = all(fast::min(imageA.read(uint2(_1852), 0).xyz, imageB.read(uint2(_1852), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    float3 _6563;
                    float3 _6581;
                    if (((_6546 || _6547) || _6548) || _6549)
                    {
                        _6495.w = 1.0;
                        _6495.y = 0.0;
                        _6581 = _1802;
                        _6563 = _1802;
                    }
                    else
                    {
                        _6581 = _6578;
                        _6563 = _6560;
                    }
                    _6577 = _6581;
                    _6559 = _6563;
                }
                else
                {
                    _6577 = _6578;
                    _6559 = _6560;
                }
                float4 _6477 = _2050;
                float4 _6478 = _6495;
                float4 _6487 = _2542;
                float2 _1491 = float2(fast::max(_3209.x, fast::max(_3209.y, _3209.z)), fast::max(_3224.x, fast::max(_3224.y, _3224.z)));
                float _1572 = _1491.y - _1491.x;
                float _1629 = fast::max(fast::max(_6477.z, _6487.z), 0.25 * length((((_2014 - float2(_1322)) * PHASE.x) + ((_2506 - float2(_1322)) * PHASE.y)) * 2.0));
                float _1634 = fast::min(_1491.x, _1491.y);
                float3 _1656 = mix(((_6559 * PHASE.y) + (_6577 * PHASE.x)) + ((_6559 - _6577) * (0.3499999940395355224609375 * ((fast::clamp(4.0 * _1572, -1.0, 1.0) + (_1572 / ((_1491.x + _1491.y) + 0.039999999105930328369140625))) * fast::min(PHASE.x, PHASE.y)))), _1802, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _1629) + (2.0 * _1634)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _1634, 0.0, 1.0)) * fast::clamp(_1629, 0.0, 1.0)));
                float3 _3616 = abs(_1656 - _1802);
                float3 _6589;
                if ((_6478.z < 0.0719999969005584716796875) && (fast::max(_3616.x, fast::max(_3616.y, _3616.z)) > (0.04500000178813934326171875 + _6478.z)))
                {
                    uint2 _3631 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _3655 = vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_3631.x), float(_3631.y)) * 4.0)), level(0.0));
                    float3 _3681 = abs(imageB.sample(linearClamp, (((float2(_1322) + _3655.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz - _1802);
                    float4 _3717 = imageA.sample(linearClamp, (((float2(_1322) + _3655.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                    float3 _3721 = abs(float3(_3717.x, _3717.y, _3717.z) - _1802);
                    float _1695 = fast::clamp(((fast::min(fast::max(_3681.x, fast::max(_3681.y, _3681.z)), fast::max(_3721.x, fast::max(_3721.y, _3721.z))) - 0.02999999932944774627685546875) - _6478.z) * 20.0, 0.0, 1.0);
                    float3 _6590;
                    if (_1695 > 0.0)
                    {
                        int2 _1703 = int2(_1322);
                        float3 _3760 = imageA.read(uint2(_1703), 0).xyz;
                        float3 _3764 = imageB.read(uint2(_1703), 0).xyz;
                        int2 _3790 = clamp(_1703 + int2(1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _3794 = imageA.read(uint2(_3790), 0).xyz;
                        float3 _3798 = imageB.read(uint2(_3790), 0).xyz;
                        float3 _3843 = abs(_3794 - _3798);
                        float _3851 = _3843.x;
                        float _3853 = _3843.y;
                        float _3855 = _3843.z;
                        float3 _3858 = abs(_3760 - _3794);
                        float _3866 = _3858.x;
                        float _3868 = _3858.y;
                        float _3870 = _3858.z;
                        float3 _3873 = abs(_3764 - _3798);
                        float _3881 = _3873.x;
                        float _3883 = _3873.y;
                        float _3885 = _3873.z;
                        float3 _3888 = abs((_3760 - _3794) - (_3764 - _3798));
                        float _3896 = _3888.x;
                        float _3898 = _3888.y;
                        float _3900 = _3888.z;
                        int2 _6924 = clamp(_1703 + int2(-1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6927 = imageA.read(uint2(_6924), 0).xyz;
                        float3 _6930 = imageB.read(uint2(_6924), 0).xyz;
                        _3843 = abs(_6927 - _6930);
                        float _6934 = _3843.x;
                        float _6936 = _3843.y;
                        float _6938 = _3843.z;
                        _3858 = abs(_3760 - _6927);
                        float _6948 = _3858.x;
                        float _6950 = _3858.y;
                        float _6952 = _3858.z;
                        _3873 = abs(_3764 - _6930);
                        float _6958 = _3873.x;
                        float _6960 = _3873.y;
                        float _6962 = _3873.z;
                        _3888 = abs((_3760 - _6927) - (_3764 - _6930));
                        float _6971 = _3888.x;
                        float _6973 = _3888.y;
                        float _6975 = _3888.z;
                        int2 _7007 = clamp(_1703 + int2(0, 1), int2(0), int2(_164.size) - int2(1));
                        float3 _7010 = imageA.read(uint2(_7007), 0).xyz;
                        float3 _7013 = imageB.read(uint2(_7007), 0).xyz;
                        _3843 = abs(_7010 - _7013);
                        float _7017 = _3843.x;
                        float _7019 = _3843.y;
                        float _7021 = _3843.z;
                        _3858 = abs(_3760 - _7010);
                        float _7031 = _3858.x;
                        float _7033 = _3858.y;
                        float _7035 = _3858.z;
                        _3873 = abs(_3764 - _7013);
                        float _7041 = _3873.x;
                        float _7043 = _3873.y;
                        float _7045 = _3873.z;
                        _3888 = abs((_3760 - _7010) - (_3764 - _7013));
                        float _7054 = _3888.x;
                        float _7056 = _3888.y;
                        float _7058 = _3888.z;
                        int2 _7090 = clamp(_1703 + int2(0, -1), int2(0), int2(_164.size) - int2(1));
                        float3 _7093 = imageA.read(uint2(_7090), 0).xyz;
                        float3 _7096 = imageB.read(uint2(_7090), 0).xyz;
                        _3843 = abs(_7093 - _7096);
                        _3858 = abs(_3760 - _7093);
                        _3873 = abs(_3764 - _7096);
                        _3888 = abs((_3760 - _7093) - (_3764 - _7096));
                        float _7148 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_3866, fast::max(_3868, _3870)), fast::max(_3881, fast::max(_3883, _3885))) - (1.39999997615814208984375 * fast::max(_3896, fast::max(_3898, _3900)))) - (0.64999997615814208984375 * _6478.z)), (fast::min(fast::max(_6948, fast::max(_6950, _6952)), fast::max(_6958, fast::max(_6960, _6962))) - (1.39999997615814208984375 * fast::max(_6971, fast::max(_6973, _6975)))) - (0.64999997615814208984375 * _6478.z)), (fast::min(fast::max(_7031, fast::max(_7033, _7035)), fast::max(_7041, fast::max(_7043, _7045))) - (1.39999997615814208984375 * fast::max(_7054, fast::max(_7056, _7058)))) - (0.64999997615814208984375 * _6478.z)), (fast::min(fast::max(_3858.x, fast::max(_3858.y, _3858.z)), fast::max(_3873.x, fast::max(_3873.y, _3873.z))) - (1.39999997615814208984375 * fast::max(_3888.x, fast::max(_3888.y, _3888.z)))) - (0.64999997615814208984375 * _6478.z));
                        _6590 = mix(_1656, _1802, float3(_1695 * (fast::clamp((_7148 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_3851, fast::max(_3853, _3855))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_6934, fast::max(_6936, _6938))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_7017, fast::max(_7019, _7021))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_3843.x, fast::max(_3843.y, _3843.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
                    }
                    else
                    {
                        _6590 = _1656;
                    }
                    _6589 = _6590;
                }
                else
                {
                    _6589 = _1656;
                }
                _6591 = float4(_6589, 1.0);
                break;
            } while(false);
            outputImage.write(_6591, uint2(_1322));
        }
        if ((_164.passValue & 4u) == 0u) {
            PHASE = _164.weights[0].xy;
            float4 _6645;
            do
            {
                float4 _3946 = imageA.read(uint2(_1322), 0);
                uint2 _4134 = uint2(vectors.get_width(), vectors.get_height());
                if (all(vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_4134.x), float(_4134.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_3946.xyz == imageB.read(uint2(_1322), 0).xyz))
                {
                    _6645 = float4(_3946.xyz, 1.0);
                    break;
                }
                float2 _4189 = float2(_1322);
                uint2 _4490 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4330 = _4189 + (vectors.sample(linearClamp, ((_4189 + float2(0.5)) / (float2(float(_4490.x), float(_4490.y)) * 4.0)), level(0.0)).zw * PHASE.x);
                uint2 _4528 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4552 = vectors.sample(linearClamp, ((_4330 + float2(0.5)) / (float2(float(_4528.x), float(_4528.y)) * 4.0)), level(0.0));
                float2 _4527 = float2(_4552.x, _4552.y);
                float2 _4338 = _4189 - (_4527 * PHASE.x);
                uint2 _4566 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4590 = vectors.sample(linearClamp, ((_4338 + float2(0.5)) / (float2(float(_4566.x), float(_4566.y)) * 4.0)), level(0.0));
                float2 _4345 = _4189 - (float2(_4590.x, _4590.y) * PHASE.x);
                uint2 _4604 = uint2(vectors.get_width(), vectors.get_height());
                float4 _4628 = vectors.sample(linearClamp, ((_4345 + float2(0.5)) / (float2(float(_4604.x), float(_4604.y)) * 4.0)), level(0.0));
                float2 _4603 = float2(_4628.x, _4628.y);
                float2 _4351 = _4330 - _4338;
                float2 _4358 = (_4345 + (_4603 * PHASE.x)) - _4189;
                float2 _6592;
                float2 _6593;
                if (((!(any(_4330 < float2(0.0)) || any(_4330 > (float2(_164.size) - float2(1.0))))) && (length(_4330 - _4189) > (length(_4345 - _4189) + 1.0))) && (dot(_4351, _4351) <= (dot(_4358, _4358) + 1.0)))
                {
                    _6593 = _4527;
                    _6592 = _4330;
                }
                else
                {
                    _6593 = _4603;
                    _6592 = _4345;
                }
                float2 _4388 = _6592 + _6593;
                uint2 _4656 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4395 = fract(_6592);
                float2 _4415 = _6592 + (((_4395 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6592 - _4189), 0.0, 1.0))) * (float2(1.0) - _4395)) * ((_4395 * 2.0) - float2(1.0)));
                float2 _4430 = _4189 + ((_4189 - _4415) * (PHASE.y / PHASE.x));
                float4 _4702 = imageA.sample(linearClamp, ((_4415 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _4705 = float3(_4702.x, _4702.y, _4702.z);
                float3 _4731 = abs(_4705 - imageB.sample(linearClamp, ((_4388 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                float4 _4466 = float4(fast::max(_4731.x, fast::max(_4731.y, _4731.z)), fast::min(length(_6593 + vectors.sample(linearClamp, ((_4388 + float2(0.5)) / (float2(float(_4656.x), float(_4656.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_6593))), 4.0), fast::min(length((_6592 + (_6593 * PHASE.x)) - _4189), 4.0), fast::min(length(_6593) * 0.0625, 4.0));
                float4 _6386 = float4(float(any(_4388 < float2(0.0)) || any(_4388 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6592 < float2(0.0)) || any(_6592 > (float2(_164.size) - float2(1.0)))));
                float2 _4192 = float2(_1322);
                uint2 _4982 = uint2(vectors.get_width(), vectors.get_height());
                float4 _5006 = vectors.sample(linearClamp, ((_4192 + float2(0.5)) / (float2(float(_4982.x), float(_4982.y)) * 4.0)), level(0.0));
                float2 _4822 = _4192 + (float2(_5006.x, _5006.y) * PHASE.y);
                uint2 _5020 = uint2(vectors.get_width(), vectors.get_height());
                float2 _5019 = vectors.sample(linearClamp, ((_4822 + float2(0.5)) / (float2(float(_5020.x), float(_5020.y)) * 4.0)), level(0.0)).zw;
                float2 _4830 = _4192 - (_5019 * PHASE.y);
                uint2 _5058 = uint2(vectors.get_width(), vectors.get_height());
                float2 _4837 = _4192 - (vectors.sample(linearClamp, ((_4830 + float2(0.5)) / (float2(float(_5058.x), float(_5058.y)) * 4.0)), level(0.0)).zw * PHASE.y);
                uint2 _5096 = uint2(vectors.get_width(), vectors.get_height());
                float2 _5095 = vectors.sample(linearClamp, ((_4837 + float2(0.5)) / (float2(float(_5096.x), float(_5096.y)) * 4.0)), level(0.0)).zw;
                float2 _4843 = _4822 - _4830;
                float2 _4850 = (_4837 + (_5095 * PHASE.y)) - _4192;
                float2 _6594;
                float2 _6595;
                if (((!(any(_4822 < float2(0.0)) || any(_4822 > (float2(_164.size) - float2(1.0))))) && (length(_4822 - _4192) > (length(_4837 - _4192) + 1.0))) && (dot(_4843, _4843) <= (dot(_4850, _4850) + 1.0)))
                {
                    _6595 = _5019;
                    _6594 = _4822;
                }
                else
                {
                    _6595 = _5095;
                    _6594 = _4837;
                }
                float2 _4880 = _6594 + _6595;
                uint2 _5148 = uint2(vectors.get_width(), vectors.get_height());
                float4 _5172 = vectors.sample(linearClamp, ((_4880 + float2(0.5)) / (float2(float(_5148.x), float(_5148.y)) * 4.0)), level(0.0));
                float2 _4887 = fract(_6594);
                float2 _4907 = _6594 + (((_4887 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_6594 - _4192), 0.0, 1.0))) * (float2(1.0) - _4887)) * ((_4887 * 2.0) - float2(1.0)));
                float2 _4922 = _4192 + ((_4192 - _4907) * (PHASE.x / PHASE.y));
                float3 _5197 = imageB.sample(linearClamp, ((_4907 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _5219 = imageA.sample(linearClamp, ((_4880 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _5223 = abs(_5197 - float3(_5219.x, _5219.y, _5219.z));
                float4 _4958 = float4(fast::max(_5223.x, fast::max(_5223.y, _5223.z)), fast::min(length(_6595 + float2(_5172.x, _5172.y)) / (1.0 + (0.100000001490116119384765625 * length(_6595))), 4.0), fast::min(length((_6594 + (_6595 * PHASE.y)) - _4192), 4.0), fast::min(length(_6595) * 0.0625, 4.0));
                float3 _4197 = imageA.read(uint2(_1322), 0).xyz;
                float3 _4201 = imageB.read(uint2(_1322), 0).xyz;
                float3 _5266 = abs(_4197 - _4201);
                float4 _6337 = _4466;
                float4 _6338 = _6386;
                float4 _6352 = _4958;
                float4 _6353 = float4(float(any(_4880 < float2(0.0)) || any(_4880 > (float2(_164.size) - float2(1.0)))), 0.0, 0.0, float(any(_6594 < float2(0.0)) || any(_6594 > (float2(_164.size) - float2(1.0)))));
                float3 _5474 = imageB.sample(linearClamp, ((_4430 + float2(0.5)) / float2(_164.size)), level(0.0)).xyz;
                float4 _5496 = imageA.sample(linearClamp, ((_4922 + float2(0.5)) / float2(_164.size)), level(0.0));
                float3 _5499 = float3(_5496.x, _5496.y, _5496.z);
                float3 _5500 = abs(_4705 - _5197);
                float _5514 = fast::max(_5500.x, fast::max(_5500.y, _5500.z));
                float3 _5529 = abs(_4705 - _5474);
                float _5339 = ((_6338.w > 0.0) || (any(_4430 < float2(0.0)) || any(_4430 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_5529.x, fast::max(_5529.y, _5529.z));
                float3 _5558 = abs(_5197 - _5499);
                float _5351 = ((_6353.w > 0.0) || (any(_4922 < float2(0.0)) || any(_4922 > (float2(_164.size) - float2(1.0))))) ? 1.0 : fast::max(_5558.x, fast::max(_5558.y, _5558.z));
                float _5367 = fast::clamp((16.0 * fast::min(fast::max(_5266.x, fast::max(_5266.y, _5266.z)), fast::min(_5339, _5351))) - 0.25, 0.0, 1.0);
                float3 _5393 = mix(_4705, _5499, float3(((fast::clamp(16.0 * (fast::min(_5339, _5514) - _5351), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _5351), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0)) * (1.0 - (_5367 * fast::clamp((0.25 * _6352.z) - 0.25, 0.0, 1.0)))));
                float3 _5400 = mix(_5197, _5474, float3(((fast::clamp(16.0 * (fast::min(_5351, _5514) - _5339), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _5339), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0)) * (1.0 - (_5367 * fast::clamp((0.25 * _6337.z) - 0.25, 0.0, 1.0)))));
                float3 _5625 = abs(_5393 - _5474);
                float3 _5640 = abs(_5400 - _5499);
                float3 _5655 = abs(_5393 - _5400);
                float _5428 = (0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_5655.x, fast::max(_5655.y, _5655.z)), 0.0, 1.0))) * fast::clamp(6.0 * fast::min(PHASE.x, PHASE.y), 0.0, 1.0);
                float3 _5437 = mix(_5393, _5474, float3((_5339 < 1.0) ? _5428 : 0.0));
                float3 _5447 = mix(_5400, _5499, float3((_5351 < 1.0) ? _5428 : 0.0));
                _6386 = _6386;
                float3 _4218 = (_4197 * PHASE.y) + (_4201 * PHASE.x);
                float3 _5670 = abs(_5437 - _5447);
                float3 _5685 = abs(_4197 - _4201);
                _6386.y = fast::max(_5670.x, fast::max(_5670.y, _5670.z));
                _6386.z = fast::max(_5685.x, fast::max(_5685.y, _5685.z));
                bool _6599;
                do
                {
                    if (_6386.z <= 0.0040000001899898052215576171875)
                    {
                        float3 _5702 = (_4197 + _4201) * 0.5;
                        float _5734 = fast::max(_5702.x, fast::max(_5702.y, _5702.z));
                        if ((_5734 >= 0.875) && ((_5734 - fast::min(_5702.x, fast::min(_5702.y, _5702.z))) >= 0.60000002384185791015625))
                        {
                            uint2 _5778 = uint2(vectors.get_width(), vectors.get_height());
                            float4 _5802 = vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_5778.x), float(_5778.y)) * 4.0)), level(0.0));
                            float3 _5828 = abs(_4197 - imageB.sample(linearClamp, (((float2(_1322) + _5802.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz);
                            float4 _5864 = imageA.sample(linearClamp, (((float2(_1322) + _5802.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                            float3 _5868 = abs(_4201 - float3(_5864.x, _5864.y, _5864.z));
                            _6599 = fast::max(fast::max(_5828.x, fast::max(_5828.y, _5828.z)), fast::max(_5868.x, fast::max(_5868.y, _5868.z))) > 0.119999997317790985107421875;
                            break;
                        }
                    }
                    _6599 = false;
                    break;
                } while(false);
                float3 _6614;
                float3 _6632;
                if (_6599)
                {
                    _6632 = _4218;
                    _6614 = _4218;
                }
                else
                {
                    _6632 = _5447;
                    _6614 = _5437;
                }
                float3 _5897 = abs(_4197 - _4201);
                float3 _6613;
                float3 _6631;
                if (all(fast::min(_4197, _4201) >= float3(0.85000002384185791015625)) && (fast::max(_5897.x, fast::max(_5897.y, _5897.z)) < 0.125))
                {
                    int2 _4255 = int2(_1322);
                    int2 _4257 = _4255 + int2(1, 0);
                    bool _6600;
                    do
                    {
                        if (any(_4257 < int2(0)) || any(_4257 >= int2(_164.size)))
                        {
                            _6600 = false;
                            break;
                        }
                        _6600 = all(fast::min(imageA.read(uint2(_4257), 0).xyz, imageB.read(uint2(_4257), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4260 = _4255 - int2(1, 0);
                    bool _6601;
                    do
                    {
                        if (any(_4260 < int2(0)) || any(_4260 >= int2(_164.size)))
                        {
                            _6601 = false;
                            break;
                        }
                        _6601 = all(fast::min(imageA.read(uint2(_4260), 0).xyz, imageB.read(uint2(_4260), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4264 = _4255 + int2(0, 1);
                    bool _6602;
                    do
                    {
                        if (any(_4264 < int2(0)) || any(_4264 >= int2(_164.size)))
                        {
                            _6602 = false;
                            break;
                        }
                        _6602 = all(fast::min(imageA.read(uint2(_4264), 0).xyz, imageB.read(uint2(_4264), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    int2 _4268 = _4255 - int2(0, 1);
                    bool _6603;
                    do
                    {
                        if (any(_4268 < int2(0)) || any(_4268 >= int2(_164.size)))
                        {
                            _6603 = false;
                            break;
                        }
                        _6603 = all(fast::min(imageA.read(uint2(_4268), 0).xyz, imageB.read(uint2(_4268), 0).xyz) >= float3(0.949999988079071044921875));
                        break;
                    } while(false);
                    float3 _6617;
                    float3 _6635;
                    if (((_6600 || _6601) || _6602) || _6603)
                    {
                        _6386.w = 1.0;
                        _6386.y = 0.0;
                        _6635 = _4218;
                        _6617 = _4218;
                    }
                    else
                    {
                        _6635 = _6632;
                        _6617 = _6614;
                    }
                    _6631 = _6635;
                    _6613 = _6617;
                }
                else
                {
                    _6631 = _6632;
                    _6613 = _6614;
                }
                float4 _6367 = _4466;
                float4 _6368 = _6386;
                float4 _6377 = _4958;
                float2 _3907 = float2(fast::max(_5625.x, fast::max(_5625.y, _5625.z)), fast::max(_5640.x, fast::max(_5640.y, _5640.z)));
                float _3988 = _3907.y - _3907.x;
                float _4045 = fast::max(fast::max(_6367.z, _6377.z), 0.25 * length((((_4430 - float2(_1322)) * PHASE.x) + ((_4922 - float2(_1322)) * PHASE.y)) * 2.0));
                float _4050 = fast::min(_3907.x, _3907.y);
                float3 _4072 = mix(((_6613 * PHASE.y) + (_6631 * PHASE.x)) + ((_6613 - _6631) * (0.3499999940395355224609375 * ((fast::clamp(4.0 * _3988, -1.0, 1.0) + (_3988 / ((_3907.x + _3907.y) + 0.039999999105930328369140625))) * fast::min(PHASE.x, PHASE.y)))), _4218, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _4045) + (2.0 * _4050)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _4050, 0.0, 1.0)) * fast::clamp(_4045, 0.0, 1.0)));
                float3 _6032 = abs(_4072 - _4218);
                float3 _6643;
                if ((_6368.z < 0.0719999969005584716796875) && (fast::max(_6032.x, fast::max(_6032.y, _6032.z)) > (0.04500000178813934326171875 + _6368.z)))
                {
                    uint2 _6047 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _6071 = vectors.sample(linearClamp, ((float2(_1322) + float2(0.5)) / (float2(float(_6047.x), float(_6047.y)) * 4.0)), level(0.0));
                    float3 _6097 = abs(imageB.sample(linearClamp, (((float2(_1322) + _6071.xy) + float2(0.5)) / float2(_164.size)), level(0.0)).xyz - _4218);
                    float4 _6133 = imageA.sample(linearClamp, (((float2(_1322) + _6071.zw) + float2(0.5)) / float2(_164.size)), level(0.0));
                    float3 _6137 = abs(float3(_6133.x, _6133.y, _6133.z) - _4218);
                    float _4111 = fast::clamp(((fast::min(fast::max(_6097.x, fast::max(_6097.y, _6097.z)), fast::max(_6137.x, fast::max(_6137.y, _6137.z))) - 0.02999999932944774627685546875) - _6368.z) * 20.0, 0.0, 1.0);
                    float3 _6644;
                    if (_4111 > 0.0)
                    {
                        int2 _4119 = int2(_1322);
                        float3 _6176 = imageA.read(uint2(_4119), 0).xyz;
                        float3 _6180 = imageB.read(uint2(_4119), 0).xyz;
                        int2 _6206 = clamp(_4119 + int2(1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6210 = imageA.read(uint2(_6206), 0).xyz;
                        float3 _6214 = imageB.read(uint2(_6206), 0).xyz;
                        float3 _6259 = abs(_6210 - _6214);
                        float _6267 = _6259.x;
                        float _6269 = _6259.y;
                        float _6271 = _6259.z;
                        float3 _6274 = abs(_6176 - _6210);
                        float _6282 = _6274.x;
                        float _6284 = _6274.y;
                        float _6286 = _6274.z;
                        float3 _6289 = abs(_6180 - _6214);
                        float _6297 = _6289.x;
                        float _6299 = _6289.y;
                        float _6301 = _6289.z;
                        float3 _6304 = abs((_6176 - _6210) - (_6180 - _6214));
                        float _6312 = _6304.x;
                        float _6314 = _6304.y;
                        float _6316 = _6304.z;
                        int2 _6675 = clamp(_4119 + int2(-1, 0), int2(0), int2(_164.size) - int2(1));
                        float3 _6678 = imageA.read(uint2(_6675), 0).xyz;
                        float3 _6681 = imageB.read(uint2(_6675), 0).xyz;
                        _6259 = abs(_6678 - _6681);
                        float _6685 = _6259.x;
                        float _6687 = _6259.y;
                        float _6689 = _6259.z;
                        _6274 = abs(_6176 - _6678);
                        float _6699 = _6274.x;
                        float _6701 = _6274.y;
                        float _6703 = _6274.z;
                        _6289 = abs(_6180 - _6681);
                        float _6709 = _6289.x;
                        float _6711 = _6289.y;
                        float _6713 = _6289.z;
                        _6304 = abs((_6176 - _6678) - (_6180 - _6681));
                        float _6722 = _6304.x;
                        float _6724 = _6304.y;
                        float _6726 = _6304.z;
                        int2 _6758 = clamp(_4119 + int2(0, 1), int2(0), int2(_164.size) - int2(1));
                        float3 _6761 = imageA.read(uint2(_6758), 0).xyz;
                        float3 _6764 = imageB.read(uint2(_6758), 0).xyz;
                        _6259 = abs(_6761 - _6764);
                        float _6768 = _6259.x;
                        float _6770 = _6259.y;
                        float _6772 = _6259.z;
                        _6274 = abs(_6176 - _6761);
                        float _6782 = _6274.x;
                        float _6784 = _6274.y;
                        float _6786 = _6274.z;
                        _6289 = abs(_6180 - _6764);
                        float _6792 = _6289.x;
                        float _6794 = _6289.y;
                        float _6796 = _6289.z;
                        _6304 = abs((_6176 - _6761) - (_6180 - _6764));
                        float _6805 = _6304.x;
                        float _6807 = _6304.y;
                        float _6809 = _6304.z;
                        int2 _6841 = clamp(_4119 + int2(0, -1), int2(0), int2(_164.size) - int2(1));
                        float3 _6844 = imageA.read(uint2(_6841), 0).xyz;
                        float3 _6847 = imageB.read(uint2(_6841), 0).xyz;
                        _6259 = abs(_6844 - _6847);
                        _6274 = abs(_6176 - _6844);
                        _6289 = abs(_6180 - _6847);
                        _6304 = abs((_6176 - _6844) - (_6180 - _6847));
                        float _6899 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_6282, fast::max(_6284, _6286)), fast::max(_6297, fast::max(_6299, _6301))) - (1.39999997615814208984375 * fast::max(_6312, fast::max(_6314, _6316)))) - (0.64999997615814208984375 * _6368.z)), (fast::min(fast::max(_6699, fast::max(_6701, _6703)), fast::max(_6709, fast::max(_6711, _6713))) - (1.39999997615814208984375 * fast::max(_6722, fast::max(_6724, _6726)))) - (0.64999997615814208984375 * _6368.z)), (fast::min(fast::max(_6782, fast::max(_6784, _6786)), fast::max(_6792, fast::max(_6794, _6796))) - (1.39999997615814208984375 * fast::max(_6805, fast::max(_6807, _6809)))) - (0.64999997615814208984375 * _6368.z)), (fast::min(fast::max(_6274.x, fast::max(_6274.y, _6274.z)), fast::max(_6289.x, fast::max(_6289.y, _6289.z))) - (1.39999997615814208984375 * fast::max(_6304.x, fast::max(_6304.y, _6304.z)))) - (0.64999997615814208984375 * _6368.z));
                        _6644 = mix(_4072, _4218, float3(_4111 * (fast::clamp((_6899 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_6267, fast::max(_6269, _6271))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_6685, fast::max(_6687, _6689))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_6768, fast::max(_6770, _6772))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_6259.x, fast::max(_6259.y, _6259.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
                    }
                    else
                    {
                        _6644 = _4072;
                    }
                    _6643 = _6644;
                }
                else
                {
                    _6643 = _4072;
                }
                _6645 = float4(_6643, 1.0);
                break;
            } while(false);
            mirroredImage.write(_6645, uint2(_1322));
            break;
        }
    } while(false);
}

