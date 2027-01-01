// Bidirectional proposal scorer for standard and balanced video flow.
#include <metal_stdlib>
using namespace metal;
constexpr sampler px(coord::pixel, filter::linear, address::clamp_to_edge);
constexpr sampler cell(coord::pixel, filter::nearest, address::clamp_to_edge);
struct Features { float4 a,b,c,d,e; };
// BEGIN WEIGHTS
inline float rank81(Features f){
    float y=0.f;
    y+=2.053851604e+00f*max(0.f,1.083019972e+00f+dot(f.a,float4(4.285914600e-01f,-1.457796335e+00f,-1.160038233e+00f,-2.607043982e+00f))+dot(f.b,float4(-4.624932632e-02f,1.491666883e-01f,-2.329764664e-01f,-3.833842650e-02f))+dot(f.c,float4(-1.110163555e-01f,-8.190032095e-02f,3.973585069e-01f,-1.774866693e-02f))+dot(f.d,float4(2.042299747e+00f,-1.883219928e-01f,-2.347396165e-01f,3.703764677e-01f))+dot(f.e,float4(-6.660637856e-01f,-4.041283205e-02f,2.098362148e-01f,1.011779189e+00f)));
    y+=1.666689634e+00f*max(0.f,3.476732969e-01f+dot(f.a,float4(-1.235813379e+00f,1.444079578e-01f,5.149075389e-01f,4.617066979e-01f))+dot(f.b,float4(1.997249722e-01f,1.281791627e-01f,8.943510056e-02f,-2.046511024e-01f))+dot(f.c,float4(-1.880119592e-01f,4.559171200e-02f,3.558650613e-01f,-1.231040657e-01f))+dot(f.d,float4(-8.020681739e-01f,2.050184011e+00f,2.144714445e-01f,-2.749678612e+00f))+dot(f.e,float4(-1.034437776e+00f,-4.616485536e-02f,-1.487591267e-01f,-8.017933965e-01f)));
    y+=-8.136481047e-01f*max(0.f,-3.745042682e-01f+dot(f.a,float4(5.737111345e-02f,-1.561932117e-01f,1.382333338e-01f,-8.344481587e-01f))+dot(f.b,float4(-2.061533928e-01f,-2.646090090e-01f,-5.372678638e-01f,2.570784092e-01f))+dot(f.c,float4(-2.306709290e-01f,2.526457310e-01f,-5.246048570e-01f,2.222269177e-01f))+dot(f.d,float4(-1.545775890e+00f,-1.816293597e+00f,1.013637707e-01f,1.564718187e-01f))+dot(f.e,float4(7.364549637e-01f,4.959778786e-01f,1.011636183e-01f,3.982145488e-01f)));
    y+=-1.126694798e+00f*max(0.f,1.744770646e+00f+dot(f.a,float4(-1.297245082e-02f,-2.700266987e-02f,1.268748999e+00f,-6.203113496e-02f))+dot(f.b,float4(3.440201283e-01f,4.557595551e-01f,6.858991981e-01f,-7.337551117e-01f))+dot(f.c,float4(-4.584259093e-01f,-1.007965803e+00f,-4.643529356e-01f,6.216843128e-01f))+dot(f.d,float4(-3.185230196e-01f,2.267959565e-01f,-1.883704662e-01f,-6.170593500e-01f))+dot(f.e,float4(3.098383248e-01f,-1.447302662e-02f,-6.771398783e-01f,1.845637560e-01f)));
    y+=-1.450926423e+00f*max(0.f,1.663072467e+00f+dot(f.a,float4(-9.469116330e-01f,-1.790594578e+00f,-4.366174638e-01f,1.114818215e+00f))+dot(f.b,float4(-4.195957184e-01f,-2.679414153e-01f,1.293958664e+00f,1.610810757e-01f))+dot(f.c,float4(1.279035807e-01f,7.672198415e-01f,-3.638074994e-01f,2.436861992e-01f))+dot(f.d,float4(5.869607329e-01f,2.786144912e-01f,-4.883434176e-01f,-5.911938548e-01f))+dot(f.e,float4(9.017865062e-01f,6.464618444e-02f,5.648345947e-01f,-1.081153631e+00f)));
    y+=-6.499564052e-01f*max(0.f,-1.014152646e+00f+dot(f.a,float4(6.236455403e-03f,3.527188599e-01f,1.456795335e+00f,9.248758554e-01f))+dot(f.b,float4(1.454948038e-01f,3.673294485e-01f,2.366294861e-01f,-4.051348865e-01f))+dot(f.c,float4(7.379651070e-02f,4.939200282e-01f,9.565857887e+00f,4.390797913e-01f))+dot(f.d,float4(1.492103457e+00f,3.513284922e+00f,1.638764739e-01f,1.200525761e-01f))+dot(f.e,float4(6.362713575e-01f,-1.633396596e-01f,9.977685288e-03f,1.492198110e-01f)));
    y+=-3.266999498e-02f*max(0.f,-2.778154612e-01f+dot(f.a,float4(5.540734902e-02f,-7.694726344e-03f,-1.692330539e-01f,-9.544409066e-02f))+dot(f.b,float4(-1.720646024e-01f,-4.358936101e-02f,6.945183128e-02f,-2.154051214e-01f))+dot(f.c,float4(-2.221441418e-01f,6.316698343e-02f,1.838107035e-02f,-7.392462343e-02f))+dot(f.d,float4(-2.432896048e-01f,-1.319713611e-02f,-1.056637242e-01f,-1.289156377e-01f))+dot(f.e,float4(-2.994178832e-01f,-1.964546554e-02f,-1.683426276e-02f,5.217185989e-02f)));
    y+=-1.737523198e+00f*max(0.f,-8.201357722e-01f+dot(f.a,float4(6.190789938e-01f,6.891905069e-01f,1.877677679e+00f,1.494814634e+00f))+dot(f.b,float4(1.686367840e-01f,1.054523885e-02f,-4.753155410e-01f,-2.686486207e-02f))+dot(f.c,float4(1.668831259e-01f,1.314298995e-02f,1.753569096e-01f,1.738077164e+00f))+dot(f.d,float4(7.214561462e+00f,6.820561886e+00f,-3.970490098e-01f,-7.348622680e-01f))+dot(f.e,float4(7.484887838e-01f,-8.687350899e-03f,-1.528537422e-01f,1.706271470e-01f)));
    y+=2.270779371e+00f*max(0.f,9.242234230e-01f+dot(f.a,float4(1.630755663e-01f,1.887497157e-01f,5.743211508e-01f,1.229892135e+00f))+dot(f.b,float4(8.493109047e-02f,-4.900033027e-02f,-2.556321025e-01f,2.652740180e-01f))+dot(f.c,float4(-1.263487637e-01f,-1.350044131e+00f,-4.343287647e-02f,1.117681623e+00f))+dot(f.d,float4(6.352587938e-01f,1.675343871e+00f,-4.606220424e-01f,3.535276353e-01f))+dot(f.e,float4(1.877007335e-01f,3.179480880e-02f,-6.416344643e-01f,-4.628021643e-02f)));
    y+=3.048500538e+00f*max(0.f,-1.604835838e-01f+dot(f.a,float4(1.780752540e+00f,-3.369911909e-01f,-2.497191906e+00f,2.478543371e-01f))+dot(f.b,float4(-5.280344561e-02f,-2.333777398e-01f,3.714342117e-01f,4.151573479e-01f))+dot(f.c,float4(2.926964760e-01f,-1.035023928e+00f,-8.222050667e-01f,1.771264553e+00f))+dot(f.d,float4(-2.816159487e+00f,-5.306859970e+00f,-4.153213501e-01f,-4.954226971e+00f))+dot(f.e,float4(2.430232987e-02f,1.602622718e-01f,-4.784491658e-01f,-3.420739174e+00f)));
    y+=9.070517495e-03f*max(0.f,-1.225403175e-01f+dot(f.a,float4(-1.296563148e-01f,1.674743146e-01f,-5.455792323e-02f,-1.339553446e-01f))+dot(f.b,float4(1.859613135e-02f,-1.789413095e-01f,8.365981281e-02f,3.952713683e-02f))+dot(f.c,float4(-1.739634275e-01f,-1.944971234e-01f,-9.996898472e-02f,-8.749130368e-02f))+dot(f.d,float4(-1.312768459e-01f,-2.230385095e-01f,2.519242093e-02f,5.913737416e-02f))+dot(f.e,float4(5.917172134e-02f,-1.244343296e-01f,-2.405171655e-02f,-1.437998563e-02f)));
    y+=-1.811348319e+00f*max(0.f,1.991807461e+00f+dot(f.a,float4(-4.190075696e-01f,-2.950147390e-01f,7.877460718e-01f,7.416630536e-02f))+dot(f.b,float4(-1.456245303e+00f,-3.241953552e-01f,5.555781126e-01f,2.848535478e-01f))+dot(f.c,float4(-4.260364771e-01f,-1.655923128e+00f,-1.373296618e+00f,-3.641495407e-01f))+dot(f.d,float4(9.669195116e-02f,-8.155595660e-01f,-4.029645920e-01f,3.726116717e-01f))+dot(f.e,float4(-5.780355334e-01f,8.403457701e-02f,-4.894608259e-01f,2.304762751e-01f)));
    y+=-1.172745705e+00f*max(0.f,1.697884321e+00f+dot(f.a,float4(-1.736692786e-01f,-3.703050911e-01f,-8.833793402e-01f,4.956991971e-02f))+dot(f.b,float4(1.011833310e+00f,8.249176741e-01f,1.165714264e+00f,-5.386952162e-01f))+dot(f.c,float4(-1.521263719e-01f,-8.215878010e-01f,4.181895405e-03f,7.477557063e-01f))+dot(f.d,float4(1.519254893e-01f,-4.933521450e-01f,2.453183830e-01f,-1.715644717e+00f))+dot(f.e,float4(5.856687948e-02f,-1.492243856e-01f,-1.230982542e+00f,-5.881422386e-02f)));
    y+=1.779786825e+00f*max(0.f,5.975581408e-01f+dot(f.a,float4(-7.493393030e-03f,8.437278867e-02f,1.591284722e-01f,2.205531597e+00f))+dot(f.b,float4(-4.306499958e-01f,-9.119921327e-01f,-1.331691265e+00f,2.401729524e-01f))+dot(f.c,float4(2.828476429e-01f,6.155667305e-01f,2.478699945e-02f,9.452257156e-01f))+dot(f.d,float4(3.732574582e-01f,3.643187284e+00f,5.823538303e-01f,9.003776908e-01f))+dot(f.e,float4(5.831317902e-01f,1.205523498e-02f,-5.985393524e-01f,-5.051038265e-01f)));
    y+=2.027842760e+00f*max(0.f,1.811079502e+00f+dot(f.a,float4(1.473238226e-03f,-3.807879388e-01f,-7.281615138e-01f,-6.515716910e-01f))+dot(f.b,float4(-1.859918088e-01f,-9.979208000e-03f,4.140049219e-01f,-3.118023574e-01f))+dot(f.c,float4(1.045414135e-01f,-8.933029771e-01f,-6.063373089e-01f,-9.249183536e-01f))+dot(f.d,float4(4.124525785e-01f,-7.041495442e-01f,8.518598676e-01f,1.035841182e-03f))+dot(f.e,float4(1.427291781e-01f,-3.288776055e-02f,-1.964205861e+00f,2.047771066e-01f)));
    y+=1.495987535e+00f*max(0.f,-2.658002973e-01f+dot(f.a,float4(1.698611975e-01f,-8.610091358e-02f,-7.194752097e-01f,1.136512876e+00f))+dot(f.b,float4(4.199218452e-01f,1.238046810e-01f,-7.532292008e-01f,3.495815396e-01f))+dot(f.c,float4(9.840712696e-02f,9.866739511e-01f,4.644358158e-01f,5.028691888e-01f))+dot(f.d,float4(-3.258751631e-01f,-1.891007572e-01f,-7.886510491e-01f,-3.094591379e+00f))+dot(f.e,float4(3.956194222e-02f,2.121263742e-02f,-9.069159031e-01f,-1.254632026e-01f)));
    y+=-1.489845157e+00f*max(0.f,7.068554759e-01f+dot(f.a,float4(-2.962184548e-01f,-2.260038406e-01f,9.637567401e-02f,-7.932558060e-01f))+dot(f.b,float4(6.359591335e-02f,-3.704111874e-01f,4.407129288e-01f,2.923741750e-02f))+dot(f.c,float4(-2.184024304e-01f,1.954046607e+00f,-3.238143444e+00f,-2.689789236e-01f))+dot(f.d,float4(8.548073769e-01f,4.711733013e-02f,2.139991075e-01f,2.096889466e-01f))+dot(f.e,float4(4.213717282e-01f,1.859481037e-01f,-5.057739019e-01f,3.526325151e-02f)));
    y+=-1.862622797e-02f*max(0.f,-2.204189003e-01f+dot(f.a,float4(-1.098599806e-01f,9.718298912e-02f,-1.166670173e-01f,-2.010111362e-01f))+dot(f.b,float4(8.568476886e-03f,2.882249095e-02f,8.341992646e-02f,1.132173091e-01f))+dot(f.c,float4(-2.331268638e-01f,-8.887218684e-02f,3.002456948e-02f,-2.810588852e-02f))+dot(f.d,float4(6.094361097e-02f,-3.664067714e-03f,-2.225064337e-01f,-1.476546377e-01f))+dot(f.e,float4(-2.589665353e-01f,-2.278696597e-01f,-1.874105036e-01f,-2.489006817e-01f)));
    y+=2.960702032e-02f*max(0.f,-1.874739230e-01f+dot(f.a,float4(-3.815425932e-02f,-9.409126639e-02f,-1.111989021e-01f,1.202021986e-01f))+dot(f.b,float4(-1.455674917e-01f,-1.086675748e-01f,3.833596036e-02f,-1.893398762e-01f))+dot(f.c,float4(-1.311675012e-01f,-1.432825029e-01f,-1.229384840e-01f,-9.859732352e-03f))+dot(f.d,float4(-1.453045607e-01f,-6.565298140e-02f,-2.754243314e-01f,8.942040615e-03f))+dot(f.e,float4(-6.210631132e-02f,-3.296689689e-02f,6.890292745e-03f,-1.859211475e-01f)));
    y+=2.232676744e+00f*max(0.f,1.363864303e+00f+dot(f.a,float4(2.200352997e-01f,3.156735301e-01f,-4.531899393e-01f,2.700153589e+00f))+dot(f.b,float4(3.373353481e-01f,1.047856063e-01f,-4.003885686e-01f,-4.223096371e-02f))+dot(f.c,float4(-8.484535664e-02f,-1.569275260e+00f,-5.753964931e-02f,6.585931778e-01f))+dot(f.d,float4(1.975018382e+00f,1.237240314e+00f,-1.707985401e-01f,3.353841007e-01f))+dot(f.e,float4(3.836834431e-01f,2.628867328e-02f,-6.703351736e-01f,-4.984273389e-02f)));
    y+=-2.857037067e+00f*max(0.f,2.466835499e+00f+dot(f.a,float4(-9.934930503e-02f,-2.761864364e-01f,-1.274048448e+00f,3.495174944e-01f))+dot(f.b,float4(-3.381194770e-01f,-8.872578144e-01f,-2.056127071e+00f,-1.169492304e-01f))+dot(f.c,float4(1.319157481e-01f,6.657280326e-01f,-1.972712725e-01f,-9.217600226e-01f))+dot(f.d,float4(-2.080816329e-01f,1.632242918e+00f,-3.096361756e-01f,9.688229561e-01f))+dot(f.e,float4(-4.563823938e-01f,-1.182960868e-01f,-6.809197068e-01f,6.846906990e-02f)));
    y+=3.513471127e+00f*max(0.f,-9.689724073e-03f+dot(f.a,float4(8.264793456e-02f,9.512462616e-01f,2.854909658e+00f,-5.431740284e-01f))+dot(f.b,float4(1.194161624e-01f,6.022094935e-02f,-1.395083964e-01f,-3.130668029e-02f))+dot(f.c,float4(-9.311606735e-02f,3.680076599e-01f,-3.149326146e-01f,4.050142765e-01f))+dot(f.d,float4(-2.225758314e+00f,6.347748756e+00f,-1.301667929e+00f,-3.008520603e+00f))+dot(f.e,float4(2.598816752e-01f,-5.512272939e-03f,2.329144394e-03f,-1.009237021e-01f)));
    y+=-1.045027614e+00f*max(0.f,4.599297643e-01f+dot(f.a,float4(-8.039956540e-02f,2.966177762e-01f,7.516095638e-01f,1.372328307e-02f))+dot(f.b,float4(8.883185983e-01f,1.315712810e+00f,6.116286516e-01f,8.151979744e-02f))+dot(f.c,float4(-4.251382649e-01f,-1.125994086e+00f,-1.387439251e+00f,4.003917575e-01f))+dot(f.d,float4(-2.415926605e-01f,-2.453310937e-01f,-4.017837942e-01f,-8.071832657e-01f))+dot(f.e,float4(6.008523107e-01f,-5.894155055e-02f,-2.887687981e-01f,7.503981236e-03f)));
    y+=-2.023932695e+00f*max(0.f,-5.362386256e-02f+dot(f.a,float4(9.416226149e-01f,8.544180989e-01f,1.765138149e+00f,3.147210598e+00f))+dot(f.b,float4(3.252283335e-01f,-9.731496684e-04f,-5.630584359e-01f,1.174400300e-01f))+dot(f.c,float4(1.276603639e-01f,-2.019281626e+00f,2.327978909e-01f,1.989810824e+00f))+dot(f.d,float4(7.576842308e+00f,-8.478565216e-01f,1.293359399e+00f,-5.218067169e-01f))+dot(f.e,float4(4.905611277e-01f,7.765305787e-02f,-5.420317054e-01f,3.302551210e-01f)));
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
