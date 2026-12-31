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

kernel void compose(constant Settings& _160 [[buffer(0)]], texture2d<float> vectors [[texture(0)]], texture2d<float> imageB [[texture(1)]], texture2d<float> imageA [[texture(2)]], texture2d<float, access::write> outputImage [[texture(3)]], texture2d<float> mapping [[texture(4)]], sampler linearClamp [[sampler(0)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    uint2 _1214 = uint2(gl_GlobalInvocationID.xy);
    do
    {
        if (any(_1214 >= _160.size))
        {
            break;
        }
        float4 axes=mapping.read(uint2(0));
        if(axes.y>.5f){
            outputImage.write(axisColor81(imageA,imageB,mapping,axes,gl_GlobalInvocationID.xy,.5f),gl_GlobalInvocationID.xy);
            break;
        }
        if (fixedHairline(imageA,imageB,gl_GlobalInvocationID.xy)) {
            float4 still=float4(imageB.read(gl_GlobalInvocationID.xy).rgb,1);
            outputImage.write(still,gl_GlobalInvocationID.xy);
            break;
        }
        uint2 _1519 = uint2(vectors.get_width(), vectors.get_height());
        if (vectors.sample(linearClamp, ((float2(_1214) + float2(0.5)) / (float2(float(_1519.x), float(_1519.y)) * 4.0)), level(0.0)).x >= 16384.0)
        {
            outputImage.write(float4(imageA.read(uint2(_1214), 0).xyz, 1.0), uint2(_1214));
            break;
        }
        float4 _1333 = imageA.read(uint2(_1214), 0);
        uint2 _1544 = uint2(vectors.get_width(), vectors.get_height());
        if (all(vectors.sample(linearClamp, ((float2(_1214) + float2(0.5)) / (float2(float(_1544.x), float(_1544.y)) * 4.0)), level(0.0)) == float4(0.0)) && all(_1333.xyz == imageB.read(uint2(_1214), 0).xyz))
        {
            outputImage.write(float4(_1333.xyz, 1.0), uint2(_1214));
            break;
        }
        float2 _1599 = float2(_1214);
        uint2 _1879 = uint2(vectors.get_width(), vectors.get_height());
        float2 _1730 = _1599 + (vectors.sample(linearClamp, ((_1599 + float2(0.5)) / (float2(float(_1879.x), float(_1879.y)) * 4.0)), level(0.0)).zw * 0.5);
        uint2 _1917 = uint2(vectors.get_width(), vectors.get_height());
        float4 _1941 = vectors.sample(linearClamp, ((_1730 + float2(0.5)) / (float2(float(_1917.x), float(_1917.y)) * 4.0)), level(0.0));
        float2 _1916 = float2(_1941.x, _1941.y);
        float2 _1738 = _1599 - (_1916 * 0.5);
        uint2 _1955 = uint2(vectors.get_width(), vectors.get_height());
        float4 _1979 = vectors.sample(linearClamp, ((_1738 + float2(0.5)) / (float2(float(_1955.x), float(_1955.y)) * 4.0)), level(0.0));
        float2 _1745 = _1599 - (float2(_1979.x, _1979.y) * 0.5);
        uint2 _1993 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2017 = vectors.sample(linearClamp, ((_1745 + float2(0.5)) / (float2(float(_1993.x), float(_1993.y)) * 4.0)), level(0.0));
        float2 _1992 = float2(_2017.x, _2017.y);
        float2 _1751 = _1730 - _1738;
        float2 _1758 = (_1745 + (_1992 * 0.5)) - _1599;
        float2 _3773;
        float2 _3774;
        if (((!(any(_1730 < float2(0.0)) || any(_1730 > (float2(_160.size) - float2(1.0))))) && (length(_1730 - _1599) > (length(_1745 - _1599) + 1.0))) && (dot(_1751, _1751) <= (dot(_1758, _1758) + 1.0)))
        {
            _3774 = _1916;
            _3773 = _1730;
        }
        else
        {
            _3774 = _1992;
            _3773 = _1745;
        }
        float2 _1788 = _3773 + _3774;
        uint2 _2045 = uint2(vectors.get_width(), vectors.get_height());
        float2 _1795 = fract(_3773);
        float2 _1815 = _3773 + (((_1795 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_3773 - _1599), 0.0, 1.0))) * (float2(1.0) - _1795)) * ((_1795 * 2.0) - float2(1.0)));
        float2 _1819 = (_1599 * 2.0) - _1815;
        float4 _2091 = imageA.sample(linearClamp, ((_1815 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2094 = float3(_2091.x, _2091.y, _2091.z);
        float3 _2120 = abs(_2094 - imageB.sample(linearClamp, ((_1788 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz);
        float4 _1855 = float4(fast::max(_2120.x, fast::max(_2120.y, _2120.z)), fast::min(length(_3774 + vectors.sample(linearClamp, ((_1788 + float2(0.5)) / (float2(float(_2045.x), float(_2045.y)) * 4.0)), level(0.0)).zw) / (1.0 + (0.100000001490116119384765625 * length(_3774))), 4.0), fast::min(length((_3773 + (_3774 * 0.5)) - _1599), 4.0), fast::min(length(_3774) * 0.0625, 4.0));
        float4 _3730 = float4(float(any(_1788 < float2(0.0)) || any(_1788 > (float2(_160.size) - float2(1.0)))), 0.0, 0.0, float(any(_3773 < float2(0.0)) || any(_3773 > (float2(_160.size) - float2(1.0)))));
        float2 _1602 = float2(_1214);
        uint2 _2355 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2379 = vectors.sample(linearClamp, ((_1602 + float2(0.5)) / (float2(float(_2355.x), float(_2355.y)) * 4.0)), level(0.0));
        float2 _2206 = _1602 + (float2(_2379.x, _2379.y) * 0.5);
        uint2 _2393 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2392 = vectors.sample(linearClamp, ((_2206 + float2(0.5)) / (float2(float(_2393.x), float(_2393.y)) * 4.0)), level(0.0)).zw;
        float2 _2214 = _1602 - (_2392 * 0.5);
        uint2 _2431 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2221 = _1602 - (vectors.sample(linearClamp, ((_2214 + float2(0.5)) / (float2(float(_2431.x), float(_2431.y)) * 4.0)), level(0.0)).zw * 0.5);
        uint2 _2469 = uint2(vectors.get_width(), vectors.get_height());
        float2 _2468 = vectors.sample(linearClamp, ((_2221 + float2(0.5)) / (float2(float(_2469.x), float(_2469.y)) * 4.0)), level(0.0)).zw;
        float2 _2227 = _2206 - _2214;
        float2 _2234 = (_2221 + (_2468 * 0.5)) - _1602;
        float2 _3775;
        float2 _3776;
        if (((!(any(_2206 < float2(0.0)) || any(_2206 > (float2(_160.size) - float2(1.0))))) && (length(_2206 - _1602) > (length(_2221 - _1602) + 1.0))) && (dot(_2227, _2227) <= (dot(_2234, _2234) + 1.0)))
        {
            _3776 = _2392;
            _3775 = _2206;
        }
        else
        {
            _3776 = _2468;
            _3775 = _2221;
        }
        float2 _2264 = _3775 + _3776;
        uint2 _2521 = uint2(vectors.get_width(), vectors.get_height());
        float4 _2545 = vectors.sample(linearClamp, ((_2264 + float2(0.5)) / (float2(float(_2521.x), float(_2521.y)) * 4.0)), level(0.0));
        float2 _2271 = fract(_3775);
        float2 _2291 = _3775 + (((_2271 * (0.60000002384185791015625 * fast::clamp(0.25 * length(_3775 - _1602), 0.0, 1.0))) * (float2(1.0) - _2271)) * ((_2271 * 2.0) - float2(1.0)));
        float2 _2295 = (_1602 * 2.0) - _2291;
        float3 _2570 = imageB.sample(linearClamp, ((_2291 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz;
        float4 _2592 = imageA.sample(linearClamp, ((_2264 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2596 = abs(_2570 - float3(_2592.x, _2592.y, _2592.z));
        float4 _2331 = float4(fast::max(_2596.x, fast::max(_2596.y, _2596.z)), fast::min(length(_3776 + float2(_2545.x, _2545.y)) / (1.0 + (0.100000001490116119384765625 * length(_3776))), 4.0), fast::min(length((_3775 + (_3776 * 0.5)) - _1602), 4.0), fast::min(length(_3776) * 0.0625, 4.0));
        float3 _1607 = imageA.read(uint2(_1214), 0).xyz;
        float3 _1611 = imageB.read(uint2(_1214), 0).xyz;
        float3 _2639 = abs(_1607 - _1611);
        float4 _3681 = _1855;
        float4 _3682 = _3730;
        float4 _3696 = _2331;
        float4 _3697 = float4(float(any(_2264 < float2(0.0)) || any(_2264 > (float2(_160.size) - float2(1.0)))), 0.0, 0.0, float(any(_3775 < float2(0.0)) || any(_3775 > (float2(_160.size) - float2(1.0)))));
        float3 _2838 = imageB.sample(linearClamp, ((_1819 + float2(0.5)) / float2(_160.size)), level(0.0)).xyz;
        float4 _2860 = imageA.sample(linearClamp, ((_2295 + float2(0.5)) / float2(_160.size)), level(0.0));
        float3 _2863 = float3(_2860.x, _2860.y, _2860.z);
        float3 _2864 = abs(_2094 - _2570);
        float _2878 = fast::max(_2864.x, fast::max(_2864.y, _2864.z));
        float3 _2893 = abs(_2094 - _2838);
        float _2712 = ((_3682.w > 0.0) || (any(_1819 < float2(0.0)) || any(_1819 > (float2(_160.size) - float2(1.0))))) ? 1.0 : fast::max(_2893.x, fast::max(_2893.y, _2893.z));
        float3 _2922 = abs(_2570 - _2863);
        float _2724 = ((_3697.w > 0.0) || (any(_2295 < float2(0.0)) || any(_2295 > (float2(_160.size) - float2(1.0))))) ? 1.0 : fast::max(_2922.x, fast::max(_2922.y, _2922.z));
        float _2740 = fast::clamp((16.0 * fast::min(fast::max(_2639.x, fast::max(_2639.y, _2639.z)), fast::min(_2712, _2724))) - 0.25, 0.0, 1.0);
        float3 _2766 = mix(_2094, _2863, float3((fast::clamp(16.0 * (fast::min(_2712, _2878) - _2724), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2724), 0.0, 1.0)) * (1.0 - (_2740 * fast::clamp((0.25 * _3696.z) - 0.25, 0.0, 1.0)))));
        float3 _2773 = mix(_2570, _2838, float3((fast::clamp(16.0 * (fast::min(_2724, _2878) - _2712), 0.0, 1.0) * fast::clamp(1.0 - (3.0 * _2712), 0.0, 1.0)) * (1.0 - (_2740 * fast::clamp((0.25 * _3681.z) - 0.25, 0.0, 1.0)))));
        float3 _2969 = abs(_2766 - _2838);
        float3 _2984 = abs(_2773 - _2863);
        float3 _2999 = abs(_2766 - _2773);
        float _2792 = 0.0500000007450580596923828125 + (0.25 * fast::clamp(4.0 * fast::max(_2999.x, fast::max(_2999.y, _2999.z)), 0.0, 1.0));
        float3 _2801 = mix(_2766, _2838, float3((_2712 < 1.0) ? _2792 : 0.0));
        float3 _2811 = mix(_2773, _2863, float3((_2724 < 1.0) ? _2792 : 0.0));
        _3730 = _3730;
        float3 _1623 = (_1607 + _1611) * 0.5;
        float3 _3014 = abs(_2801 - _2811);
        float3 _3029 = abs(_1607 - _1611);
        _3730.y = fast::max(_3014.x, fast::max(_3014.y, _3014.z));
        _3730.z = fast::max(_3029.x, fast::max(_3029.y, _3029.z));
        bool _3780;
        do
        {
            if (_3730.z <= 0.0040000001899898052215576171875)
            {
                float3 _3046 = (_1607 + _1611) * 0.5;
                float _3078 = fast::max(_3046.x, fast::max(_3046.y, _3046.z));
                if ((_3078 >= 0.875) && ((_3078 - fast::min(_3046.x, fast::min(_3046.y, _3046.z))) >= 0.60000002384185791015625))
                {
                    uint2 _3122 = uint2(vectors.get_width(), vectors.get_height());
                    float4 _3146 = vectors.sample(linearClamp, ((float2(_1214) + float2(0.5)) / (float2(float(_3122.x), float(_3122.y)) * 4.0)), level(0.0));
                    float3 _3172 = abs(_1607 - imageB.sample(linearClamp, (((float2(_1214) + _3146.xy) + float2(0.5)) / float2(_160.size)), level(0.0)).xyz);
                    float4 _3208 = imageA.sample(linearClamp, (((float2(_1214) + _3146.zw) + float2(0.5)) / float2(_160.size)), level(0.0));
                    float3 _3212 = abs(_1611 - float3(_3208.x, _3208.y, _3208.z));
                    _3780 = fast::max(fast::max(_3172.x, fast::max(_3172.y, _3172.z)), fast::max(_3212.x, fast::max(_3212.y, _3212.z))) > 0.119999997317790985107421875;
                    break;
                }
            }
            _3780 = false;
            break;
        } while(false);
        float3 _3795;
        float3 _3813;
        if (_3780)
        {
            _3813 = _1623;
            _3795 = _1623;
        }
        else
        {
            _3813 = _2811;
            _3795 = _2801;
        }
        float3 _3241 = abs(_1607 - _1611);
        float3 _3794;
        float3 _3812;
        if (all(fast::min(_1607, _1611) >= float3(0.85000002384185791015625)) && (fast::max(_3241.x, fast::max(_3241.y, _3241.z)) < 0.125))
        {
            int2 _1660 = int2(_1214);
            int2 _1662 = _1660 + int2(1, 0);
            bool _3781;
            do
            {
                if (any(_1662 < int2(0)) || any(_1662 >= int2(_160.size)))
                {
                    _3781 = false;
                    break;
                }
                _3781 = all(fast::min(imageA.read(uint2(_1662), 0).xyz, imageB.read(uint2(_1662), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1665 = _1660 - int2(1, 0);
            bool _3782;
            do
            {
                if (any(_1665 < int2(0)) || any(_1665 >= int2(_160.size)))
                {
                    _3782 = false;
                    break;
                }
                _3782 = all(fast::min(imageA.read(uint2(_1665), 0).xyz, imageB.read(uint2(_1665), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1669 = _1660 + int2(0, 1);
            bool _3783;
            do
            {
                if (any(_1669 < int2(0)) || any(_1669 >= int2(_160.size)))
                {
                    _3783 = false;
                    break;
                }
                _3783 = all(fast::min(imageA.read(uint2(_1669), 0).xyz, imageB.read(uint2(_1669), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            int2 _1673 = _1660 - int2(0, 1);
            bool _3784;
            do
            {
                if (any(_1673 < int2(0)) || any(_1673 >= int2(_160.size)))
                {
                    _3784 = false;
                    break;
                }
                _3784 = all(fast::min(imageA.read(uint2(_1673), 0).xyz, imageB.read(uint2(_1673), 0).xyz) >= float3(0.949999988079071044921875));
                break;
            } while(false);
            float3 _3798;
            float3 _3816;
            if (((_3781 || _3782) || _3783) || _3784)
            {
                _3730.w = 1.0;
                _3730.y = 0.0;
                _3816 = _1623;
                _3798 = _1623;
            }
            else
            {
                _3816 = _3813;
                _3798 = _3795;
            }
            _3812 = _3816;
            _3794 = _3798;
        }
        else
        {
            _3812 = _3813;
            _3794 = _3795;
        }
        float4 _3711 = _1855;
        float4 _3712 = _3730;
        float4 _3721 = _2331;
        float2 _1263 = float2(fast::max(_2969.x, fast::max(_2969.y, _2969.z)), fast::max(_2984.x, fast::max(_2984.y, _2984.z)));
        float _1373 = _1263.y - _1263.x;
        float _1415 = fast::max(fast::max(_3711.z, _3721.z), 0.25 * length((_1819 - float2(_1214)) + (_2295 - float2(_1214))));
        float _1420 = fast::min(_1263.x, _1263.y);
        float3 _1442 = mix(((_3794 + _3812) * 0.5) + ((_3794 - _3812) * (0.17499999701976776123046875 * (fast::clamp(4.0 * _1373, -1.0, 1.0) + (_1373 / ((_1263.x + _1263.y) + 0.039999999105930328369140625))))), _1623, float3(((0.100000001490116119384765625 + (0.4000000059604644775390625 * fast::clamp(((0.5 * _1415) + (2.0 * _1420)) - 0.25, 0.0, 1.0))) * fast::clamp(4.0 * _1420, 0.0, 1.0)) * fast::clamp(_1415, 0.0, 1.0)));
        float3 _3376 = abs(_1442 - _1623);
        float3 _3824;
        if ((_3712.z < 0.0719999969005584716796875) && (fast::max(_3376.x, fast::max(_3376.y, _3376.z)) > (0.04500000178813934326171875 + _3712.z)))
        {
            uint2 _3391 = uint2(vectors.get_width(), vectors.get_height());
            float4 _3415 = vectors.sample(linearClamp, ((float2(_1214) + float2(0.5)) / (float2(float(_3391.x), float(_3391.y)) * 4.0)), level(0.0));
            float3 _3441 = abs(imageB.sample(linearClamp, (((float2(_1214) + _3415.xy) + float2(0.5)) / float2(_160.size)), level(0.0)).xyz - _1623);
            float4 _3477 = imageA.sample(linearClamp, (((float2(_1214) + _3415.zw) + float2(0.5)) / float2(_160.size)), level(0.0));
            float3 _3481 = abs(float3(_3477.x, _3477.y, _3477.z) - _1623);
            float _1481 = fast::clamp(((fast::min(fast::max(_3441.x, fast::max(_3441.y, _3441.z)), fast::max(_3481.x, fast::max(_3481.y, _3481.z))) - 0.02999999932944774627685546875) - _3712.z) * 20.0, 0.0, 1.0);
            float3 _3825;
            if (_1481 > 0.0)
            {
                int2 _1489 = int2(_1214);
                float3 _3520 = imageA.read(uint2(_1489), 0).xyz;
                float3 _3524 = imageB.read(uint2(_1489), 0).xyz;
                int2 _3550 = clamp(_1489 + int2(1, 0), int2(0), int2(_160.size) - int2(1));
                float3 _3554 = imageA.read(uint2(_3550), 0).xyz;
                float3 _3558 = imageB.read(uint2(_3550), 0).xyz;
                float3 _3603 = abs(_3554 - _3558);
                float _3611 = _3603.x;
                float _3613 = _3603.y;
                float _3615 = _3603.z;
                float3 _3618 = abs(_3520 - _3554);
                float _3626 = _3618.x;
                float _3628 = _3618.y;
                float _3630 = _3618.z;
                float3 _3633 = abs(_3524 - _3558);
                float _3641 = _3633.x;
                float _3643 = _3633.y;
                float _3645 = _3633.z;
                float3 _3648 = abs((_3520 - _3554) - (_3524 - _3558));
                float _3656 = _3648.x;
                float _3658 = _3648.y;
                float _3660 = _3648.z;
                int2 _3855 = clamp(_1489 + int2(-1, 0), int2(0), int2(_160.size) - int2(1));
                float3 _3858 = imageA.read(uint2(_3855), 0).xyz;
                float3 _3861 = imageB.read(uint2(_3855), 0).xyz;
                _3603 = abs(_3858 - _3861);
                float _3865 = _3603.x;
                float _3867 = _3603.y;
                float _3869 = _3603.z;
                _3618 = abs(_3520 - _3858);
                float _3879 = _3618.x;
                float _3881 = _3618.y;
                float _3883 = _3618.z;
                _3633 = abs(_3524 - _3861);
                float _3889 = _3633.x;
                float _3891 = _3633.y;
                float _3893 = _3633.z;
                _3648 = abs((_3520 - _3858) - (_3524 - _3861));
                float _3902 = _3648.x;
                float _3904 = _3648.y;
                float _3906 = _3648.z;
                int2 _3938 = clamp(_1489 + int2(0, 1), int2(0), int2(_160.size) - int2(1));
                float3 _3941 = imageA.read(uint2(_3938), 0).xyz;
                float3 _3944 = imageB.read(uint2(_3938), 0).xyz;
                _3603 = abs(_3941 - _3944);
                float _3948 = _3603.x;
                float _3950 = _3603.y;
                float _3952 = _3603.z;
                _3618 = abs(_3520 - _3941);
                float _3962 = _3618.x;
                float _3964 = _3618.y;
                float _3966 = _3618.z;
                _3633 = abs(_3524 - _3944);
                float _3972 = _3633.x;
                float _3974 = _3633.y;
                float _3976 = _3633.z;
                _3648 = abs((_3520 - _3941) - (_3524 - _3944));
                float _3985 = _3648.x;
                float _3987 = _3648.y;
                float _3989 = _3648.z;
                int2 _4021 = clamp(_1489 + int2(0, -1), int2(0), int2(_160.size) - int2(1));
                float3 _4024 = imageA.read(uint2(_4021), 0).xyz;
                float3 _4027 = imageB.read(uint2(_4021), 0).xyz;
                _3603 = abs(_4024 - _4027);
                _3618 = abs(_3520 - _4024);
                _3633 = abs(_3524 - _4027);
                _3648 = abs((_3520 - _4024) - (_3524 - _4027));
                float _4079 = fast::max(fast::max(fast::max(fast::max(0.0, (fast::min(fast::max(_3626, fast::max(_3628, _3630)), fast::max(_3641, fast::max(_3643, _3645))) - (1.39999997615814208984375 * fast::max(_3656, fast::max(_3658, _3660)))) - (0.64999997615814208984375 * _3712.z)), (fast::min(fast::max(_3879, fast::max(_3881, _3883)), fast::max(_3889, fast::max(_3891, _3893))) - (1.39999997615814208984375 * fast::max(_3902, fast::max(_3904, _3906)))) - (0.64999997615814208984375 * _3712.z)), (fast::min(fast::max(_3962, fast::max(_3964, _3966)), fast::max(_3972, fast::max(_3974, _3976))) - (1.39999997615814208984375 * fast::max(_3985, fast::max(_3987, _3989)))) - (0.64999997615814208984375 * _3712.z)), (fast::min(fast::max(_3618.x, fast::max(_3618.y, _3618.z)), fast::max(_3633.x, fast::max(_3633.y, _3633.z))) - (1.39999997615814208984375 * fast::max(_3648.x, fast::max(_3648.y, _3648.z)))) - (0.64999997615814208984375 * _3712.z));
                _3825 = mix(_1442, _1623, float3(_1481 * (fast::clamp((_4079 - 0.04500000178813934326171875) * 12.0, 0.0, 1.0) * fast::clamp(((((fast::clamp((0.104999996721744537353515625 - fast::max(_3611, fast::max(_3613, _3615))) * 17.0, 0.0, 1.0) + fast::clamp((0.104999996721744537353515625 - fast::max(_3865, fast::max(_3867, _3869))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_3948, fast::max(_3950, _3952))) * 17.0, 0.0, 1.0)) + fast::clamp((0.104999996721744537353515625 - fast::max(_3603.x, fast::max(_3603.y, _3603.z))) * 17.0, 0.0, 1.0)) - 1.39999997615814208984375) * 0.819999992847442626953125, 0.0, 1.0))));
            }
            else
            {
                _3825 = _1442;
            }
            _3824 = _3825;
        }
        else
        {
            _3824 = _1442;
        }
        outputImage.write(float4(_3824, 1.0), uint2(_1214));
        break;
    } while(false);
}

