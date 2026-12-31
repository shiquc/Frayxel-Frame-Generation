#define TRAIN81 1
// Bidirectional proposal scorer for standard and balanced video flow.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel, filter::linear, address::clamp_to_edge);
constexpr sampler cell(coord::pixel, filter::nearest, address::clamp_to_edge);
struct Features { float4 a,b,c,d,e; };
// BEGIN WEIGHTS
inline float rank81(Features f){
    float y=0.f;
    y+=2.041725397e+00f*max(0.f,1.378475070e+00f+dot(f.a,float4(4.640930891e-01f,-1.674757838e+00f,-7.736561298e-01f,-1.517219305e+00f))+dot(f.b,float4(3.502987921e-01f,1.184057072e-01f,-7.249767184e-01f,-4.375303090e-01f))+dot(f.c,float4(3.814208806e-01f,-7.939749956e-01f,-3.859724104e-02f,-2.903118134e-01f))+dot(f.d,float4(6.126728058e-01f,-1.038543463e+00f,-1.148165390e-01f,7.811347842e-01f))+dot(f.e,float4(-1.371157020e-01f,-8.130815625e-02f,-1.497274876e+00f,1.340295434e+00f)));
    y+=3.569293261e+00f*max(0.f,1.300103217e-01f+dot(f.a,float4(1.738302708e+00f,-1.080823541e+00f,-2.448941469e+00f,-2.195585966e+00f))+dot(f.b,float4(-4.393562675e-03f,-2.078285664e-01f,3.244996965e-01f,2.962828577e-01f))+dot(f.c,float4(2.536370456e-01f,-8.033396602e-01f,-1.196716189e+00f,1.993561268e+00f))+dot(f.d,float4(-5.431899548e+00f,-6.290851593e+00f,-2.765516937e-01f,-3.124538660e+00f))+dot(f.e,float4(2.365496159e-01f,1.027759537e-01f,-7.498424053e-01f,-3.960804224e+00f)));
    y+=-1.190956712e+00f*max(0.f,1.150353432e+00f+dot(f.a,float4(-2.497230470e-01f,7.247241735e-01f,1.364248991e+00f,7.687538266e-01f))+dot(f.b,float4(-1.482815623e+00f,-5.726967379e-02f,-2.626455069e+00f,3.690426648e-01f))+dot(f.c,float4(-6.617125273e-01f,6.653019190e-01f,-6.826195866e-02f,-1.546195626e+00f))+dot(f.d,float4(-7.482641339e-01f,-6.158966422e-01f,-6.783283353e-01f,-6.421332061e-02f))+dot(f.e,float4(2.456732839e-01f,2.218765616e-01f,5.588767529e-01f,1.985150278e-01f)));
    y+=1.267659426e+00f*max(0.f,-1.219817698e-01f+dot(f.a,float4(-3.177421987e-01f,-4.628988504e-01f,-6.542556286e-01f,-8.647140861e-01f))+dot(f.b,float4(2.403881848e-01f,4.607734457e-02f,-1.625684351e-01f,3.037708402e-01f))+dot(f.c,float4(-4.545766115e-02f,4.977859259e-01f,1.448457479e+00f,5.486380458e-01f))+dot(f.d,float4(7.397568226e-02f,1.645945430e+00f,-1.430104852e+00f,-2.968322992e+00f))+dot(f.e,float4(-1.596736908e+00f,6.640748680e-02f,-1.523923993e+00f,-5.172125064e-03f)));
    y+=-1.611872196e+00f*max(0.f,1.849837184e+00f+dot(f.a,float4(-3.533714116e-01f,2.453189939e-01f,1.633019328e+00f,5.286479592e-01f))+dot(f.b,float4(-2.943473682e-02f,9.611566365e-02f,7.418787479e-01f,-9.884099960e-01f))+dot(f.c,float4(1.845328212e-01f,1.070514679e+00f,-2.108621836e+00f,1.854803801e+00f))+dot(f.d,float4(-7.917292118e-01f,-5.990784168e-01f,-1.607199311e+00f,-1.266976953e+00f))+dot(f.e,float4(1.834697127e+00f,-5.923648551e-02f,-4.333596230e-01f,9.607108682e-02f)));
    y+=1.591603905e-01f*max(0.f,-3.715720773e-01f+dot(f.a,float4(-2.839144170e-01f,6.079985574e-02f,3.934253938e-03f,-1.268997043e-02f))+dot(f.b,float4(1.182403974e-02f,8.908804506e-03f,-1.913185790e-02f,-3.741218746e-01f))+dot(f.c,float4(-2.142083794e-01f,-2.256206237e-02f,-9.866179526e-02f,9.863719344e-02f))+dot(f.d,float4(-3.378258049e-01f,-1.707657725e-01f,5.026904494e-02f,5.715921521e-02f))+dot(f.e,float4(-1.273891181e-01f,-1.443245858e-01f,-1.007574126e-01f,-1.649633646e-01f)));
    y+=-1.821757197e+00f*max(0.f,7.098249793e-01f+dot(f.a,float4(4.936453104e-01f,1.422123194e+00f,9.282737970e-01f,-6.556799412e-01f))+dot(f.b,float4(-6.571173668e-01f,-3.725891113e-01f,8.941369504e-02f,-3.180315197e-01f))+dot(f.c,float4(-9.225375205e-02f,1.634978890e+00f,-4.768198431e-01f,-6.971188188e-01f))+dot(f.d,float4(-7.530437708e-01f,4.193097055e-01f,-6.138878465e-01f,-8.674925566e-01f))+dot(f.e,float4(-3.194942713e+00f,-1.034372449e-01f,-7.759150863e-01f,4.735950530e-01f)));
    y+=-1.048421025e+00f*max(0.f,-1.508371592e+00f+dot(f.a,float4(9.749918580e-01f,1.006358266e+00f,1.175114512e+00f,-3.681164086e-01f))+dot(f.b,float4(-3.072860539e-01f,4.626970887e-01f,5.194724798e-01f,-3.957813382e-01f))+dot(f.c,float4(1.569641232e-01f,-1.514673233e+00f,2.376187563e+00f,1.283229828e+00f))+dot(f.d,float4(-8.421480060e-01f,-1.051512957e+00f,5.788104534e-01f,-1.180337787e+00f))+dot(f.e,float4(6.152395606e-01f,-1.168617606e-01f,4.652806371e-02f,3.195002973e-01f)));
    y+=1.546120167e+00f*max(0.f,1.805896908e-01f+dot(f.a,float4(3.944385052e-01f,4.571074843e-01f,-7.141892612e-02f,7.062571645e-01f))+dot(f.b,float4(-4.472231269e-01f,-4.677186012e-01f,-1.443718076e+00f,8.865295351e-02f))+dot(f.c,float4(5.733019486e-02f,1.246670246e+00f,2.593442798e-01f,5.748449564e-01f))+dot(f.d,float4(-7.059077024e-01f,5.562432408e-01f,-3.562255800e-01f,3.757259846e-01f))+dot(f.e,float4(1.763955206e-01f,1.012066156e-01f,-9.157546610e-02f,3.183460981e-02f)));
    y+=-1.997616053e+00f*max(0.f,-2.699938536e+00f+dot(f.a,float4(-4.606743529e-02f,7.750610262e-02f,1.425029635e+00f,2.418132685e-02f))+dot(f.b,float4(2.339739650e-01f,8.378301859e-01f,2.757724285e+00f,6.033041701e-02f))+dot(f.c,float4(-1.529369801e-01f,-3.379363567e-02f,-2.237339318e-01f,2.647834420e-01f))+dot(f.d,float4(1.384979784e-01f,-1.350340486e+00f,2.266275585e-01f,-1.139025569e+00f))+dot(f.e,float4(2.479335070e-01f,-9.217649698e-03f,5.143784881e-01f,-3.420672119e-01f)));
    y+=3.671205759e+00f*max(0.f,-9.719452262e-02f+dot(f.a,float4(-1.798078716e-01f,1.195686936e+00f,2.002987623e+00f,-6.244153380e-01f))+dot(f.b,float4(-1.108881980e-01f,-5.140806362e-02f,1.888769567e-01f,-1.187088490e-01f))+dot(f.c,float4(-1.917278469e-01f,3.014549911e-01f,9.568631649e-03f,2.551710606e-01f))+dot(f.d,float4(-3.670365736e-02f,6.743923187e+00f,-1.206414819e+00f,-2.457994938e+00f))+dot(f.e,float4(3.114901483e-01f,-1.882456616e-02f,-2.148417532e-01f,-1.955571175e-01f)));
    y+=-2.858340740e-01f*max(0.f,-1.898896694e-01f+dot(f.a,float4(1.255244017e-01f,-1.458508968e-01f,-8.719772100e-02f,6.884766370e-02f))+dot(f.b,float4(1.448135972e-01f,-1.800889969e-01f,2.119272761e-02f,-1.498119533e-01f))+dot(f.c,float4(-8.838468790e-02f,-1.404256821e-01f,-2.793970518e-02f,-1.826913506e-01f))+dot(f.d,float4(-1.604395211e-01f,-1.183819771e-01f,2.671261877e-02f,-7.105703466e-03f))+dot(f.e,float4(1.041532494e-02f,-1.321242303e-01f,-8.193417639e-02f,8.818788826e-02f)));
    return y;
}
// END WEIGHTS
inline float2 side81(float4 v,bool rev){return rev?v.zw:v.xy;}
inline float bounded81(float x,float scale){return x/(x+scale);}
inline float4 ring81(texture2d<float> v,float2 q){return v.sample(cell,q);}
inline float2 pick81(texture2d<float> field,texture2d<float> lum,texture2d<float> transfer,float2 p,uint2 gid,bool rev,
                     texture2d<float,access::write> logTex) {
    float2 g=float2(gid)+.5f;
    float2 c=side81(field.read(gid),rev);
    float2 size=float2(lum.get_width(),lum.get_height());
    float2 dirs[4]={float2(1,0),float2(-1,0),float2(0,1),float2(0,-1)};
    float2 props[9]; props[0]=c;
    float2 local[4];
    float mixed=0;
    for(int i=0;i<4;i++){
        local[i]=side81(ring81(field,g+dirs[i]),rev);
        props[i+1]=side81(ring81(field,g+dirs[i]*3.f),rev);
        mixed+=bounded81(length(c-props[i+1]),3.f);
    }

    props[5]=2.f*side81(transfer.sample(cell,p*.125f),rev);
    props[6]=2.f*side81(transfer.sample(px,p*.125f),rev);
    props[7]=-side81(field.sample(cell,(p+c)*.25f),!rev);
    props[8]=0;
    int s=rev?1:0;
    float a=lum.sample(px,p)[s];
    float4 near,far;
    for(int i=0;i<4;i++){
        near[i]=lum.sample(px,p+dirs[i]*1.75f)[s];
        far[i]=lum.sample(px,p+dirs[i]*6.f)[s];
    }
    float4 unit=float4(.25f);
    float tex=dot(abs(near-a),unit),wide=dot(abs(far-a),unit);
    float best=-1e6f; float2 chosen=c;
    for(int k=0;k<9;k++){
        float2 v=props[k];
#ifndef TRAIN81
        if(k>0 && length_squared(v-c)<.0225f) continue;
#endif
        float2 q=p+v;
        float2 back=side81(field.sample(px,q*.25f),!rev);
        float2 backN=side81(field.sample(cell,q*.25f),!rev);
        float cycle=length(v+back),roundTrip=length(v+backN);
        float b=lum.sample(px,q)[1-s];
        float4 nb,fb;
        float support=0,broad=0;
        for(int i=0;i<4;i++){
            nb[i]=lum.sample(px,q+dirs[i]*1.75f)[1-s];
            fb[i]=lum.sample(px,q+dirs[i]*6.f)[1-s];
            support+=bounded81(length(v-local[i]),1.5f);
            broad+=bounded81(length(v-props[i+1]),3.f);
        }
        float4 r=abs(nb-near);
        float diff=abs(a-b),fine=dot(r,unit),coarse=dot(abs(fb-far),unit);
        float mag=length(v),delta=length(c-v);
        Features f;
        f.a=float4(bounded81(diff,.036f),bounded81(fine,.04f),bounded81(coarse,.06f),bounded81(dot(abs((nb-b)-(near-a)),unit),.04f));
        f.b=float4(bounded81(cycle,1.5f),bounded81(roundTrip,2.f),bounded81(cycle,2.f+.18f*mag),bounded81(delta,3.f));
        f.c=float4(support*.25f,broad*.25f,mixed*.25f, bounded81(mag,14.f));
        f.d=float4(bounded81(tex,.04f),bounded81(wide,.07f), bounded81(fine,.008f+tex),bounded81(coarse,.02f+wide));
        f.e=float4(any(q<.5f)||any(q>size-.5f), k==0,mag<.01f,bounded81(min(min(r.x,r.y),min(r.z,r.w)),.025f));
#ifdef TRAIN81
        if(gid.x%4==1 && gid.y%4==1){
            uint2 idx=uint2((gid.x/4*9+k)*6,gid.y/4*2+s);
            logTex.write(float4(v,0,0),idx);
            logTex.write(f.a,idx+uint2(1,0));logTex.write(f.b,idx+uint2(2,0));logTex.write(f.c,idx+uint2(3,0));
            logTex.write(f.d,idx+uint2(4,0));logTex.write(f.e,idx+uint2(5,0));
        }
#endif
        float score=rank81(f);
        if(score>best){best=score;chosen=v;}
    }
    return chosen;
}
kernel void rankMotion81(texture2d<float> field [[texture(0)]],texture2d<float> lum [[texture(1)]],
  texture2d<float,access::write> dst [[texture(2)]],
#ifdef TRAIN81
  texture2d<float,access::write> logTex [[texture(4)]],
#endif
  texture2d<float> transfer [[texture(3)]],
  texture2d<float> mapping [[texture(
#ifdef TRAIN81
5
#else
4
#endif
)]],
  uint2 gid [[thread_position_in_grid]]){
    if(any(gid>=uint2(field.get_width(),field.get_height())))return;
    float4 v=field.read(gid);
#ifdef TRAIN81
    if(gid.x%4!=1||gid.y%4!=1){dst.write(v,gid);return;}
#else

    #define logTex dst
#endif
    float2 p=min(float2(gid)*4+2.f,float2(lum.get_width(),lum.get_height())-.5f);
#ifndef TRAIN81
    float axis=mapping.read(uint2(0)).y;
    if(axis>.5f){
        float2 normal=axis<1.5f?float2(1,0):float2(0,1);
        float width=dot(normal,float2(lum.get_width(),lum.get_height()));
        float x=dot(normal,p)/width;
        float4 transform=mapping.read(uint2(0));
        float scale=transform.z, shift=transform.w;
        float2 z=float2((x-.5f)*scale+shift,x-.5f),u=z;
        for(int j=0;j<5;j++){
            u.x=z.x+mapping.sample(px,float2((u.x+.5f)*512.f,1.5f)).x;
            u.y=z.y-mapping.sample(px,float2((u.y+.5f)*512.f,1.5f)).x;
        }
        float a=(2.f*u.x-z.x-z.y)*width;
        float b=((2.f*u.y-z.y-shift)/scale-z.y)*width;
        dst.write(float4(normal*a,normal*b),gid);
        return;
    }
    if(v.x>=16384.f){dst.write(v,gid);return;}
#endif
    float2 a=pick81(field,lum,transfer,p,gid,false,logTex);
    float2 b=pick81(field,lum,transfer,p,gid,true,logTex);
    dst.write(float4(a,b),gid);
}
