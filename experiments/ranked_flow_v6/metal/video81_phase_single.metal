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

kernel void composeAt(constant Settings& _160 [[buffer(0)]], texture2d<float> vectors [[texture(0)]], texture2d<float> imageB [[texture(1)]], texture2d<float> imageA [[texture(2)]], texture2d<float, access::write> outputImage [[texture(3)]], texture2d<float> mapping [[texture(4)]], sampler linearClamp [[sampler(0)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    uint2 _1280 = uint2(gl_GlobalInvocationID.xy);
    do
    {
        if (any(_1280 >= _160.size))
        {
            break;
        }
        float4 axes=mapping.read(uint2(0));
        if(axes.y>.5f){
            outputImage.write(axisColor81(imageA,imageB,mapping,axes,gl_GlobalInvocationID.xy,_160.weights[30].y),gl_GlobalInvocationID.xy);
            break;
        }
        if (fixedHairline(imageA,imageB,gl_GlobalInvocationID.xy)) {
            float4 still=float4(imageB.read(gl_GlobalInvocationID.xy).rgb,1);
            outputImage.write(still,gl_GlobalInvocationID.xy);
            break;
        }
        uint2 _1608 = uint2(vectors.get_width(), vectors.get_height());
        if (vectors.sample(linearClamp, ((float2(_1280) + float2(0.5)) / (float2(float(_1608.x), float(_1608.y)) * 4.0)), level(0.0)).x >= 16384.0)
        {
            outputImage.write(float4(select(imageB.read(uint2(_1280), 0).xyz, imageA.read(uint2(_1280), 0).xyz, bool3(_160.weights[30].y <= 0.5)), 1.0), uint2(_1280));
            break;
        }
        float4 _1402 = imageA.read(uint2(_1280), 0);
        uint2 _1633 = uint2(vectors.get_width(), vectors.get_height());
        if (all(vectors.sample(linearClamp, ((float2(_1280) + float2(0.5)) / (float2(float(_1633.x), float(_1633.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_1402.xyz == imageB.read(uint2(_1280), 0).xyz))
        {
            outputImage.write(float4(_1402.xyz, 1.0), uint2(_1280));
            break;
        }
        float2 _1688 = float2(_1280);
        uint2 _1989 = uint2(vectors.get_width(), vectors.get_height());
        float2 _1829 = _1688 + (vectors.sample(linearClamp, ((_1688 + float2(0.5)) / (float2(float(_1989.x), float(_1989.y)) * 4.0)), level(0.0)).zw * _160.weights[30].y);
        uint2 _2027 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2051 = vectors.sample(linearClamp, ((_1829 + float2(0.5)) / (float2(float(_2027.x), float(_2027.y)) * 4.0)), level(0.0));
        float2 _2026 = float2(_2051.x, _2051.y);
        float2 _1837 = _1688 - (_2026 * _160.weights[30].y);
        uint2 _2065 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2089 = vectors.sample(linearClamp, ((_1837 + float2(0.5)) / (float2(float(_2065.x), float(_2065.y)) * 4.0)), level(0.0));
        float2 _1844 = _1688 - (float2(_2089.x, _2089.y) * _160.weights[30].y);
        uint2 _2103 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2127 = vectors.sample(linearClamp, ((_1844 + float2(0.5)) / (float2(float(_2103.x), float(_2103.y)) * 4.0)), level(0.0));
        float2 _2102 = float2(_2127.x, _2127.y);
        float2 _1850 = _1829 - _1837;
        float2 _1857 = (_1844 + (_2102 * _160.weights[30].y)) - _1688;
        float2 _3928;
        float2 _3929;
        if (((!(any(_1829 < float2(0.0)) || any(_1829 > (float2(_160.size) - float2(1.0))))) && (length(_1829 - _1688) > (length(_1844 - _1688) + 1.0))) && (dot(_1850, _1850) <= (dot(_1857, _1857) + 1.0)))
        {
            _3929 = _2026;
            _3928 = _1829;
        }
        else
        {
            _3929 = _2102;
            _3928 = _1844;
        }
        float2 _1887 = _3928 + _3929;
        uint2 _2155 = uint2(vectors.get_width(), vectors.get_height());
        float2 _1894 = fract(_3928);
        float2 _1914 = _3928 + (((_1894 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_3928 - _1688), 0.0, 1.0))) * (float2(1.0) - _1894)) * ((_1894 * 2.0) - float2(1.0)));
        float2 _1929 = _1688 + ((_1688 - _1914) * (_160.weights[30].z / _160.weights[30].y));
        float4 _2201 = imageA.sample(linearClamp, ((_1914 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2204 = float3(_2201.x, _2201.y, _2201.z);
        float3 _2230 = abs(_2204 - imageB.sample(linearClamp, ((_1887 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz);
        float4 _1965 = float4(fast::max(_2230.x, fast::max(_2230.y, _2230.z)), fast::min(length(_3929 + vectors.sample(linearClamp, ((_1887 + float2(0.5)) / (float2(float(_2155.x), float(_2155.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_3929))), 4.0), fast::min(length((_3928 + (_3929 * _160.weights[30].y)) - _1688), 4.0), fast::min(length(_3929) * 0.0625, 4.0));
        float4 _3885 = float4(float(any(_1887 < float2(0.0)) || any(_1887 > (float2(_160.size) - float2(1.0)))), 0.0, 0.0, float(any(_3928 < float2(0.0)) || any(_3928 > (float2(_160.size) - float2(1.0)))));
        float2 _1691 = float2(_1280);
        uint2 _2481 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2505 = vectors.sample(linearClamp, ((_1691 + float2(0.5)) / (float2(float(_2481.x), float(_2481.y)) * 4.0)), level(0.0));
        float2 _2321 = _1691 + (float2(_2505.x, _2505.y) * _160.weights[30].z);
        uint2 _2519 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2518 = vectors.sample(linearClamp, ((_2321 + float2(0.5)) / (float2(float(_2519.x), float(_2519.y)) * 4.0)), level(0.0)).zw;
        float2 _2329 = _1691 - (_2518 * _160.weights[30].z);
        uint2 _2557 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2336 = _1691 - (vectors.sample(linearClamp, ((_2329 + float2(0.5)) / (float2(float(_2557.x), float(_2557.y)) * 4.0)), level(0.0)).zw * _160.weights[30].z);
        uint2 _2595 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2594 = vectors.sample(linearClamp, ((_2336 + float2(0.5)) / (float2(float(_2595.x), float(_2595.y)) * 4.0)), level(0.0)).zw;
        float2 _2342 = _2321 - _2329;
        float2 _2349 = (_2336 + (_2594 * _160.weights[30].z)) - _1691;
        float2 _3930;
        float2 _3931;
        if (((!(any(_2321 < float2(0.0)) || any(_2321 > (float2(_160.size) - float2(1.0))))) && (length(_2321 - _1691) > (length(_2336 - _1691) + 1.0))) && (dot(_2342, _2342) <= (dot(_2349, _2349) + 1.0)))
        {
            _3931 = _2518;
            _3930 = _2321;
        }
        else
        {
            _3931 = _2594;
            _3930 = _2336;
        }
        float2 _2379 = _3930 + _3931;
        uint2 _2647 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2671 = vectors.sample(linearClamp, ((_2379 + float2(0.5)) / (float2(float(_2647.x), float(_2647.y)) * 4.0)), level(0.0));
        float2 _2386 = fract(_3930);
        float2 _2406 = _3930 + (((_2386 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_3930 - _1691), 0.0, 1.0))) * (float2(1.0) - _2386)) * ((_2386 * 2.0) - float2(1.0)));
        float2 _2421 = _1691 + ((_1691 - _2406) * (_160.weights[30].y / _160.weights[30].z));
        float3 _2696 = imageB.sample(linearClamp, ((_2406 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz;
        float4 _2718 = imageA.sample(linearClamp, ((_2379 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2722 = abs(_2696 - float3(_2718.x, _2718.y, _2718.z));
        float4 _2457 = float4(fast::max(_2722.x, fast::max(_2722.y, _2722.z)), fast::min(length(_3931 + float2(_2671.x, _2671.y)) / (1.0 + (0.100000001490116119384765625 * length(_3931))), 4.0), fast::min(length((_3930 + (_3931 * _160.weights[30].z)) - _1691), 4.0), fast::min(length(_3931) * 0.0625, 4.0));
        float3 _1696 = imageA.read(uint2(_1280), 0).xyz;
        float3 _1700 = imageB.read(uint2(_1280), 0).xyz;
        float3 _2765 = abs(_1696 - _1700);
        float4 _3836 = _1965;
        float4 _3837 = _3885;
        float4 _3851 = _2457;
        float4 _3852 = float4(float(any(_2379 < float2(0.0)) || any(_2379 > (float2(_160.size) - float2(1.0)))), 0.0, 0.0, float(any(_3930 < float2(0.0)) || any(_3930 > (float2(_160.size) - float2(1.0)))));
        float3 _2973 = imageB.sample(linearClamp, ((_1929 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz;
        float4 _2995 = imageA.sample(linearClamp, ((_2421 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2998 = float3(_2995.x, _2995.y, _2995.z);
        float3 _2999 = abs(_2204 - _2696);
        float _3013 = fast::max(_2999.x, fast::max(_2999.y, _2999.z));
        float3 _3028 = abs(_2204 - _2973);
        float _2838 = ((_3837.w > 0.0) || (any(_1929 < float2(0.0)) || any(_1929 > (float2(_160.size) - float2(1.0))))) ? 1.0 : fast::max(_3028.x, fast::max(_3028.y, _3028.z));
        float3 _3057 = abs(_2696 - _2998);
        float _2850 = ((_3852.w > 0.0) || (any(_2421 < float2(0.0)) || any(_2421 > (float2(_160.size) - float2(1.0))))) ? 1.0 : fast::max(_3057.x, fast::max(_3057.y, _3057.z));
        float _2866 = fast::clamp((16.0 * fast::min(fast::max(_2765.x, fast::max(_2765.y, _2765.z)), fast::min(_2838, _2850))) - 0.25, 0.0, 1.0);
        float3 _2892 = mix(_2204, _2998, float3(((fast::clamp(16.0 * (fast::min(_2838, _3013) - _2850), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2850), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(_160.weights[30].y, _160.weights[30].z), 0.0, 1.0)) * (1.0 - (_2866 * fast::clamp((0.25 * _3851.z) - 0.25, 0.0, 1.0)))));
        float3 _2899 = mix(_2696, _2973, float3(((fast::clamp(16.0 * (fast::min(_2850, _3013) - _2838), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2838), 0.0, 1.0)) * fast::clamp(6.0 * fast::min(_160.weights[30].y, _160.weights[30].z), 0.0, 1.0)) * (1.0 - (_2866 * fast::clamp((0.25 * _3836.z) - 0.25, 0.0, 1.0)))));
        float3 _3124 = abs(_2892 - _2973);
        float3 _3139 = abs(_2899 - _2998);
        float3 _3154 = abs(_2892 - _2899);
        float _2927 = (0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_3154.x, fast::max(_3154.y, _3154.z)), 0.0, 1.0))) * fast::clamp(6.0 * fast::min(_160.weights[30].y, _160.weights[30].z), 0.0, 1.0);
        float3 _2936 = mix(_2892, _2973, float3((_2838 < 1.0) ? _2927 : 0.0));
        float3 _2946 = mix(_2899, _2998, float3((_2850 < 1.0) ? _2927 : 0.0));
        _3885 = _3885;
        float3 _1717 = (_1696 * _160.weights[30].z) + (_1700 * _160.weights[30].y);
        float3 _3169 = abs(_2936 - _2946);
        float3 _3184 = abs(_1696 - _1700);
        _3885.y = fast::max(_3169.x, fast::max(_3169.y, _3169.z));
        _3885.z = fast::max(_3184.x, fast::max(_3184.y, _3184.z));
        bool _3935;
        do
        {
            if (_3885.z <= 0.0040000001899898052215576171875)
            {
                float3 _3201 = (_1696 + _1700) * 0.5;
                float _3233 = fast::max(_3201.x, fast::max(_3201.y, _3201.z));
                if ((_3233 >= 0.875) && ((_3233 - fast::min(_3201.x, fast::min(_3201.y, _3201.z))) >= 0.60000002384185791015625))
                {
                    uint2 _3277 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _3301 = vectors.sample(linearClamp, ((float2(_1280) + float2(0.5)) / (float2(float(_3277.x), float(_3277.y)) * 4.0)), level(0.0));
                    float3 _3327 = abs(_1696 - imageB.sample(linearClamp, (((float2(_1280) + _3301.xy) + float2(0.5)) / float2(_160.size)), level(0.0)).xyz);
                    float4 _3363 = imageA.sample(linearClamp, (((float2(_1280) + _3301.zw) + float2(0.5)) / float2(_160.size)), level(0.0));
                    float3 _3367 = abs(_1700 - float3(_3363.x, _3363.y, _3363.z));
                    _3935 = fast::max(fast::max(_3327.x, fast::max(_3327.y, _3327.z)), fast::max(_3367.x, fast::max(_3367.y, _3367.z))) > 0.119999997317790985107421875;
                    break;
                }
            }
            _3935 = false;
            break;
        } while(false);
        float3 _3950;
        float3 _3968;
        if (_3935)
        {
            _3968 = _1717;
            _3950 = _1717;
        }
        else
        {
            _3968 = _2946;
            _3950 = _2936;
        }
        float3 _3396 = abs(_1696 - _1700);
        float3 _3949;
        float3 _3967;
        if (all(fast::min(_1696, _1700) >= float3(0.85000002384185791015625)) && (fast::max(_3396.x, fast::max(_3396.y, _3396.z)) < 0.125))
        {
            int2 _1754 = int2(_1280);
            int2 _1756 = _1754 + int2(1, 0);
            bool _3936;
            do
            {
                if (any(_1756 < int2(0)) || any(_1756 >= int2(_160.size)))
                {
                    _3936 = false;
                    break;
                }
                _3936 = all(fast::min(imageA.read(uint2(_1756), 0).xyz, imageB.read(uint2(_1756), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1759 = _1754 - int2(1, 0);
            bool _3937;
            do
            {
                if (any(_1759 < int2(0)) || any(_1759 >= int2(_160.size)))
                {
                    _3937 = false;
                    break;
                }
                _3937 = all(fast::min(imageA.read(uint2(_1759), 0).xyz, imageB.read(uint2(_1759), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1763 = _1754 + int2(0, 1);
            bool _3938;
            do
            {
                if (any(_1763 < int2(0)) || any(_1763 >= int2(_160.size)))
                {
                    _3938 = false;
                    break;
                }
                _3938 = all(fast::min(imageA.read(uint2(_1763), 0).xyz, imageB.read(uint2(_1763), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1767 = _1754 - int2(0, 1);
            bool _3939;
            do
            {
                if (any(_1767 < int2(0)) || any(_1767 >= int2(_160.size)))
                {
                    _3939 = false;
                    break;
                }
                _3939 = all(fast::min(imageA.read(uint2(_1767), 0).xyz, imageB.read(uint2(_1767), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            float3 _3953;
            float3 _3971;
            if (((_3936 || _3937) || _3938) || _3939)
            {
                _3885.w = 1.0;
                _3885.y = 0.0;
                _3971 = _1717;
                _3953 = _1717;
            }
            else
            {
                _3971 = _3968;
                _3953 = _3950;
            }
            _3967 = _3971;
            _3949 = _3953;
        }
        else
        {
            _3967 = _3968;
            _3949 = _3950;
        }
        float4 _3866 = _1965;
        float4 _3867 = _3885;
        float4 _3876 = _2457;
        float2 _1329 = float2(fast::max(_3124.x, fast::max(_3124.y, _3124.z)), fast::max(_3139.x, fast::max(_3139.y, _3139.z)));
        float _1447 = _1329.y - _1329.x;
        float _1504 = fast::max(fast::max(_3866.z, _3876.z), 0.25 * length((((_1929 - float2(_1280)) * _160.weights[30].y) + ((_2421 - float2(_1280)) * _160.weights[30].z)) * 2.0));
        float _1509 = fast::min(_1329.x, _1329.y);
        float3 _1531 = mix(((_3949 * _160.weights[30].z) + (_3967 * _160.weights[30].y)) + ((_3949 - _3967) * (0.3499999940395355224609375 * ((fast::clamp(4.0 * _1447, -1.0, 1.0) + (_1447 / ((_1329.x + _1329.y) + 0.039999999105930328369140625))) * fast::min(_160.weights[30].y, _160.weights[30].z)))), _1717, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _1504) + (2.0 * _1509)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _1509, 0.0, 1.0)) * fast::clamp(_1504, 0.0, 1.0)));
        float3 _3531 = abs(_1531 - _1717);
        float3 _3979;
        if ((_3867.z < 0.0719999969005584716796875) && (fast::max(_3531.x, fast::max(_3531.y, _3531.z)) > (0.04500000178813934326171875 + _3867.z)))
        {
            uint2 _3546 = uint2(vectors.get_width(), vectors.get_height());
            float4 _3570 = vectors.sample(linearClamp, ((float2(_1280) + float2(0.5)) / (float2(float(_3546.x), float(_3546.y)) * 4.0)), level(0.0));
            float3 _3596 = abs(imageB.sample(linearClamp, (((float2(_1280) + _3570.xy) + float2(0.5)) / float2(_160.size)), level(0.0)).xyz - _1717);
            float4 _3632 = imageA.sample(linearClamp, (((float2(_1280) + _3570.zw) + float2(0.5)) / float2(_160.size)), level(0.0));
            float3 _3636 = abs(float3(_3632.x, _3632.y, _3632.z) - _1717);
            float _1570 = fast::clamp(((fast::min(fast::max(_3596.x, fast::max(_3596.y, _3596.z)), fast::max(_3636.x, fast::max(_3636.y, _3636.z))) - 0.02999999932944774627685546875) - _3867.z) * 20.0, 0.0, 1.0);
            float3 _3980;
            if (_1570 > 0.0)
            {
                int2 _1578 = int2(_1280);
                float3 _3675 = imageA.read(uint2(_1578), 0).xyz;
                float3 _3679 = imageB.read(uint2(_1578), 0).xyz;
                int2 _3705 = clamp(_1578 + int2(1, 0), int2(0), int2(_160.size) - int2(1));
                float3 _3709 = imageA.read(uint2(_3705), 0).xyz;
                float3 _3713 = imageB.read(uint2(_3705), 0).xyz;
                float3 _3758 = abs(_3709 - _3713);
                float _3766 = _3758.x;
                float _3768 = _3758.y;
                float _3770 = _3758.z;
                float3 _3773 = abs(_3675 - _3709);
                float _3781 = _3773.x;
                float _3783 = _3773.y;
                float _3785 = _3773.z;
                float3 _3788 = abs(_3679 - _3713);
                float _3796 = _3788.x;
                float _3798 = _3788.y;
                float _3800 = _3788.z;
                float3 _3803 = abs((_3675 - _3709) - (_3679 - _3713));
                float _3811 = _3803.x;
                float _3813 = _3803.y;
                float _3815 = _3803.z;
                int2 _4010 = clamp(_1578 + int2(-1, 0), int2(0), int2(_160.size) - int2(1));
                float3 _4013 = imageA.read(uint2(_4010), 0).xyz;
                float3 _4016 = imageB.read(uint2(_4010), 0).xyz;
                _3758 = abs(_4013 - _4016);
                float _4020 = _3758.x;
                float _4022 = _3758.y;
                float _4024 = _3758.z;
                _3773 = abs(_3675 - _4013);
                float _4034 = _3773.x;
                float _4036 = _3773.y;
                float _4038 = _3773.z;
                _3788 = abs(_3679 - _4016);
                float _4044 = _3788.x;
                float _4046 = _3788.y;
                float _4048 = _3788.z;
                _3803 = abs((_3675 - _4013) - (_3679 - _4016));
                float _4057 = _3803.x;
                float _4059 = _3803.y;
                float _4061 = _3803.z;
                int2 _4093 = clamp(_1578 + int2(0, 1), int2(0), int2(_160.size) - int2(1));
                float3 _4096 = imageA.read(uint2(_4093), 0).xyz;
                float3 _4099 = imageB.read(uint2(_4093), 0).xyz;
                _3758 = abs(_4096 - _4099);
                float _4103 = _3758.x;
                float _4105 = _3758.y;
                float _4107 = _3758.z;
                _3773 = abs(_3675 - _4096);
                float _4117 = _3773.x;
                float _4119 = _3773.y;
                float _4121 = _3773.z;
                _3788 = abs(_3679 - _4099);
                float _4127 = _3788.x;
                float _4129 = _3788.y;
                float _4131 = _3788.z;
                _3803 = abs((_3675 - _4096) - (_3679 - _4099));
                float _4140 = _3803.x;
                float _4142 = _3803.y;
                float _4144 = _3803.z;
                int2 _4176 = clamp(_1578 + int2(0, -1), int2(0), int2(_160.size) - int2(1));
                float3 _4179 = imageA.read(uint2(_4176), 0).xyz;
                float3 _4182 = imageB.read(uint2(_4176), 0).xyz;
                _3758 = abs(_4179 - _4182);
                _3773 = abs(_3675 - _4179);
                _3788 = abs(_3679 - _4182);
                _3803 = abs((_3675 - _4179) - (_3679 - _4182));
                float _4234 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_3781, fast::max(_3783, _3785)), fast::max(_3796, fast::max(_3798, _3800))) - (1.39999997615814208984375 * fast::max(_3811, fast::max(_3813, _3815)))) - (0.64999997615814208984375 * _3867.z)), (fast::min(fast::max(_4034, fast::max(_4036, _4038)), fast::max(_4044, fast::max(_4046, _4048))) - (1.39999997615814208984375 * fast::max(_4057, fast::max(_4059, _4061)))) - (0.64999997615814208984375 * _3867.z)), (fast::min(fast::max(_4117, fast::max(_4119, _4121)), fast::max(_4127, fast::max(_4129, _4131))) - (1.39999997615814208984375 * fast::max(_4140, fast::max(_4142, _4144)))) - (0.64999997615814208984375 * _3867.z)), (fast::min(fast::max(_3773.x, fast::max(_3773.y, _3773.z)), fast::max(_3788.x, fast::max(_3788.y, _3788.z))) - (1.39999997615814208984375 * fast::max(_3803.x, fast::max(_3803.y, _3803.z)))) - (0.64999997615814208984375 * _3867.z));
                _3980 = mix(_1531, _1717, float3(_1570 * (fast::clamp((_4234 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_3766, fast::max(_3768, _3770))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_4020, fast::max(_4022, _4024))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_4103, fast::max(_4105, _4107))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_3758.x, fast::max(_3758.y, _3758.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
            }
            else
            {
                _3980 = _1531;
            }
            _3979 = _3980;
        }
        else
        {
            _3979 = _1531;
        }
        outputImage.write(float4(_3979, 1.0), uint2(_1280));
        break;
    } while(false);
}

