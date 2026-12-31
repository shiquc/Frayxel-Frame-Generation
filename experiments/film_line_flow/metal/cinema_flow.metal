#define CINEMA_MODEL_GAIN 1.0f
#define CINEMA_PROTECT 2
#define CINEMA_GATE 1
#define CINEMA_LINE 3
#include <metal_stdlib>
using namespace metal;
#ifndef CINEMA_MODEL_GAIN
#define CINEMA_MODEL_GAIN 1.0f
#endif
#ifndef CINEMA_PROTECT
#define CINEMA_PROTECT 0
#endif
#ifndef CINEMA_LINE
#define CINEMA_LINE 0
#endif
#ifndef CINEMA_GATE
#define CINEMA_GATE 0
#endif
#define CINEMA_VERSION 1
#define CINEMA_INPUT 24
#define CINEMA_HIDDEN 16
constant float w0[384] = {0.00150929589f,0.389726728f,0.118153781f,0.0338762179f,-0.582621694f,-0.760575533f,0.0646412373f,0.0443514511f,-0.00968655013f,0.101876982f,0.262510329f,0.199824378f,-0.327217996f,-0.222816467f,0.0704381615f,-0.136443883f,0.153029114f,0.323113114f,0.219024435f,0.171555549f,0.449440867f,-0.00962755457f,-0.0177094415f,0.16621004f,0.150358319f,-0.466064155f,0.164339185f,-0.129783988f,-0.530590892f,0.617006421f,0.102304749f,0.0240875222f,0.0881033316f,0.33095029f,0.0481040552f,0.00453074323f,-0.0716219842f,-0.064135462f,-0.0231140126f,-0.311779648f,-0.080505982f,-0.354851663f,-0.1455369f,0.44553712f,-0.439340532f,0.033004906f,0.0251446571f,0.0699396133f,-0.286804914f,-0.449392796f,-0.088728644f,0.0367660709f,0.640994191f,0.464232713f,0.134966895f,0.0446760245f,-0.0125189004f,0.143397152f,0.275400788f,0.0587268993f,-0.276866972f,-0.0790907145f,0.103042357f,-0.0667594671f,-0.567989945f,-0.215485394f,0.419042945f,-0.230154768f,-0.0735378042f,-0.00793472771f,0.00346924551f,0.186995715f,0.0420032553f,-0.614279926f,-0.0188725851f,-0.194943622f,-0.128177121f,-0.164493129f,0.195259929f,-0.454589367f,-0.760601938f,0.323903292f,0.00928987563f,-0.37924543f,0.402745187f,0.751086831f,-0.339188695f,0.343185872f,-0.387078345f,-0.1685213f,0.428339362f,-0.0825605467f,0.118446961f,-0.0704825372f,-0.0245470945f,0.275379568f,0.109242842f,-0.131155327f,0.00471957959f,0.0562903807f,-0.141461164f,-0.064750582f,0.107140906f,0.00312651671f,-0.101546854f,0.0113729937f,0.399938047f,0.459862351f,0.035688024f,-0.858115017f,0.343049318f,-0.0152233057f,1.23343289f,-0.0562745966f,0.353985339f,-0.0681816489f,0.0746865943f,-0.0471908972f,-0.0555605404f,-0.395180792f,-0.320655406f,0.770316601f,0.017151f,0.023821203f,-0.0850820243f,0.455437601f,-0.178861797f,0.584916592f,-0.317093104f,-0.302114964f,0.265660107f,-0.211620018f,0.108229734f,-0.316538215f,-0.119358316f,0.377917111f,0.132071376f,-0.132441044f,0.165042162f,-0.012397225f,-0.006134592f,-0.0513946638f,0.0753287897f,0.0298195761f,-0.0155477608f,-0.11257606f,0.00428373553f,0.149670154f,-0.324262917f,0.457398713f,-0.321074128f,-0.143108293f,-0.0417899564f,-0.0032532732f,0.136824653f,-0.140803769f,-0.0523701496f,-0.180108935f,0.0416715592f,-0.279687196f,0.370257944f,-0.288451523f,0.751356304f,-0.000384392217f,0.0785336941f,0.0404112935f,0.0136190467f,0.609439194f,0.18778345f,-0.0102107003f,0.266145974f,-0.0161739457f,-0.193922073f,-0.0832954347f,0.198438093f,0.147471517f,-0.448303163f,0.437282205f,0.431490302f,-0.822113097f,0.272316068f,0.211885065f,-0.656930506f,0.168249369f,-0.174764186f,-0.00204090099f,0.35061723f,0.177982181f,-0.147714049f,-0.0403172038f,-0.000429376698f,-0.333517134f,-0.0139753222f,-0.424612343f,-0.00644702697f,-0.463181257f,0.0677666813f,-0.0678432584f,0.0171120819f,-0.10247352f,-0.203225166f,0.284909725f,0.505734682f,0.200097442f,-1.22161412f,-0.765216887f,0.217816412f,-1.13515353f,-0.0483260639f,0.281163692f,0.754549801f,0.00987999141f,-0.440441489f,-0.0168809108f,-0.000967341475f,-0.122438073f,-0.298721969f,0.00632712431f,-0.0702619702f,0.20580782f,-0.22392647f,-0.612258196f,-0.0675165653f,-0.115942292f,0.0471521951f,0.0964871272f,0.0566963479f,0.33693251f,0.0463828072f,-0.299884081f,0.137795866f,0.155524775f,0.340893894f,-0.317727476f,0.205593184f,-0.669016004f,0.434566736f,0.00435822224f,0.0279750414f,0.0688452125f,0.346459478f,-0.153956831f,0.233655363f,0.10311804f,-0.392398506f,-0.440776378f,0.0682793185f,-0.0737635344f,-0.052783601f,-0.0154337063f,0.36180681f,0.172081187f,0.185195833f,0.0371805914f,0.25898698f,0.112415746f,0.117999405f,-0.0515505075f,0.77655828f,0.317216367f,0.232573271f,0.00680183619f,0.10026513f,-0.283575058f,-0.295611024f,0.200781971f,-0.0512868538f,-0.0424844548f,0.650846004f,-0.184379935f,0.154134184f,-0.13519761f,0.0264832582f,0.135110542f,0.0567455925f,0.0118394485f,-0.128797248f,0.163254648f,-0.228227109f,-0.144860819f,-0.610420167f,0.122189961f,0.236321062f,-0.129418701f,0.0687173083f,0.0446709506f,0.0310500134f,0.161837444f,0.0591217391f,0.22709614f,-0.0598077066f,0.35123083f,0.0230703503f,0.208065376f,-0.0825102106f,0.200523376f,-0.134085506f,0.233198732f,0.467063338f,0.040450152f,-1.28822279f,-0.566376388f,0.339174151f,-1.13163984f,-0.068485111f,-0.158658177f,0.638600528f,-0.105369478f,0.0227300692f,-0.0274740271f,0.0140984347f,-0.0629482493f,-0.21504958f,-0.00291626365f,-0.254898667f,0.0266585182f,0.205965072f,0.106382981f,-0.169308558f,0.0886693597f,-0.565822363f,0.477544516f,0.479512155f,-0.913954437f,0.334214538f,-0.0233376008f,-0.792035282f,0.227324963f,0.103409618f,-0.0795408562f,0.438550502f,-0.0696909204f,0.0288090538f,-0.0622891262f,0.0401275828f,-0.187297016f,-0.226515532f,-0.0119633442f,-0.0736500695f,-0.128073514f,0.00407756539f,0.0711556077f,-0.278398097f,-0.0537938252f,-0.0992219597f,0.0651721135f,0.113111205f,-0.0567554571f,0.286708832f,0.490831256f,-0.0316839218f,0.0878147706f,-0.379558563f,0.00627426663f,0.486448407f,-0.00839846488f,-0.149286717f,-0.0166353639f,-0.13518776f,-0.770394862f,0.11408183f,0.0832198411f,-0.0522894114f,0.337867409f,-0.0649292991f,-0.256307513f,-0.0744738802f,0.00293841842f,-0.131182253f,0.470459938f,0.268391222f,-0.0659438744f,0.0171164591f,0.132431641f,-0.0489159487f,0.230821267f,0.134570777f,-0.135370612f,0.696351349f,0.208881736f,1.2675513f,-0.0111438837f,0.0546315201f,-0.29091838f};
constant float b0[16] = {0.291887432f,0.454109848f,0.188068897f,0.131622225f,0.248327881f,0.166610509f,0.0127387233f,0.237529129f,-0.0226899795f,0.11963968f,0.373599142f,0.310016543f,-0.0198957752f,0.0898741633f,0.143015787f,-0.0537314266f};
constant float w1[256] = {-0.103375271f,0.0661000684f,0.371646941f,-0.161727846f,0.525267005f,0.109376751f,0.160907775f,-0.0635785088f,0.504263043f,0.304143786f,0.435955256f,-0.173348114f,-0.0539334714f,-0.0756184235f,0.448341817f,0.217841819f,0.133458227f,0.70396179f,-0.411067605f,-0.313661635f,-0.491845846f,-0.30182898f,0.0463763587f,0.475299627f,0.44293949f,0.165552258f,-0.193597808f,-0.712762296f,0.0889662132f,-0.591616273f,-0.898396969f,0.82701242f,0.489849269f,-0.0415823236f,-0.264771253f,0.485201776f,0.431309938f,0.0501793437f,0.29280594f,0.42274788f,0.00643278332f,-0.228317335f,0.464751244f,-0.0370169878f,0.152808324f,-0.341259509f,0.00354538346f,-0.029109478f,0.388393193f,-0.0266102962f,-0.384331346f,0.502797186f,0.189201981f,0.181472346f,0.530409455f,0.33767122f,-0.321472824f,-0.286859304f,0.382730126f,0.257885247f,0.268913001f,-0.237311959f,-0.00882483926f,0.166212648f,-0.438537121f,-0.35278523f,0.656811118f,0.177506715f,0.134502068f,-0.0262095444f,-0.30058226f,-0.225277483f,0.364348322f,0.262943923f,-0.192375585f,0.575290978f,0.0628492907f,0.680688322f,0.455433905f,0.107808769f,-0.110692516f,-0.0655534342f,0.300682724f,-0.00804305263f,0.231322482f,0.291766316f,0.0620101988f,-0.898356855f,-0.060555622f,0.188516974f,-0.290183961f,0.796154499f,0.165190682f,0.603361011f,0.495956421f,0.508783638f,-0.668432355f,-1.32014585f,0.150760248f,0.646942616f,0.370847583f,-0.63520062f,0.805654526f,0.85694021f,-1.36367726f,-1.22429717f,0.0838684663f,0.512439787f,-0.152436927f,-0.544894159f,0.386609018f,0.0888674706f,-0.30093357f,0.413064837f,0.179428175f,0.315858215f,-0.0296318363f,0.104724102f,0.52658534f,0.252714425f,0.744423985f,-0.00144991756f,0.414744109f,-0.206605837f,-0.260409296f,0.0280624963f,0.226246282f,-0.151756614f,0.325110435f,-0.0393413901f,-0.574874103f,-0.173839048f,-0.264977127f,-0.117878184f,0.0366618857f,-0.217564225f,-0.0165259615f,0.25905627f,-0.0724565759f,-0.276742578f,0.729590297f,-0.519151866f,-0.910787106f,0.334488153f,0.250688076f,-0.0124744251f,-0.135429353f,0.320408285f,0.171480745f,0.314774841f,0.129237458f,0.378716558f,-0.444715858f,0.110753402f,0.660621226f,0.252491534f,0.439094633f,-0.249606654f,0.12160784f,0.230866402f,-0.259121805f,0.0575675368f,0.628447592f,0.436215848f,0.360270172f,0.499580085f,0.402909607f,-0.41050747f,0.620712161f,0.279640883f,0.205933228f,0.222640529f,-0.435128301f,0.334152311f,0.435800523f,-0.318511218f,0.399377167f,-0.465730041f,0.292207479f,0.0894861072f,0.263750166f,0.411807626f,-0.0590498596f,-0.628501594f,-0.00230089924f,0.30253768f,-0.0353553556f,0.554510593f,0.550719261f,0.58038646f,0.0162888411f,0.14591004f,0.658207059f,-0.091366604f,-0.0950130895f,0.618623078f,0.512495697f,0.216140494f,0.542376816f,0.471554995f,-0.116808146f,-0.0597467273f,0.286198735f,0.119535752f,0.415914744f,-0.297820717f,0.150745392f,0.270869911f,0.265074015f,-0.210953116f,-0.0704617947f,0.428967744f,0.220892176f,0.196844801f,-0.0750618055f,-0.428163379f,-0.329935163f,0.395626664f,0.0319097042f,0.414712667f,0.665026486f,0.566887677f,0.497643799f,0.366850913f,0.637239933f,-0.0278343279f,0.237995014f,0.541162312f,-0.0329068378f,0.6294626f,-0.0191359259f,0.0944398269f,-0.287023544f,-0.195036948f,-0.399588704f,0.0754673108f,0.257467657f,0.203304619f,0.792078137f,-0.183103621f,-0.322518528f,0.316316932f,0.305261254f,0.300894558f,0.398466945f,0.556426167f,0.466994643f,0.230139449f,0.476961166f,-0.0731661022f,0.0613449775f,-0.267460138f,-0.44790712f,0.083371222f,0.328889996f,-0.232818976f};
constant float b1[16] = {-0.345880717f,0.522846222f,0.292894691f,0.131691501f,0.267763406f,0.127028733f,-0.551434517f,0.109042376f,0.381012321f,-0.16551663f,-0.237556532f,0.113846682f,-0.125848621f,-0.0353298411f,-0.497313142f,0.0529020503f};
constant float w2[64] = {0.269545346f,-0.884103179f,0.176997632f,0.153135881f,-0.387514561f,-0.146761879f,2.16743898f,-0.00802503247f,-0.613012254f,0.175456598f,0.154321998f,0.0236673597f,0.269571275f,0.125055552f,0.643102288f,0.165104017f,-0.449816078f,0.284694076f,0.217083529f,0.21889925f,0.117725417f,0.1612297f,-0.224170804f,0.157950118f,0.253209293f,-0.245010123f,0.0427008644f,0.141657397f,-0.00859049056f,-0.0502343662f,-0.156813249f,0.116635464f,-0.0527884699f,-0.442474157f,-0.299824029f,-0.222822338f,0.3227171f,0.515167654f,-0.532542527f,-0.0814282224f,-0.171771273f,-0.208906204f,0.220690802f,0.323576391f,-0.276269078f,0.331667811f,-0.446225971f,-0.0228242129f,0.207854643f,0.154147863f,-0.083618708f,-0.158916876f,0.107139878f,-0.109241053f,-0.00324892136f,0.339014888f,-0.390162766f,-0.250872672f,0.379124314f,-0.236224785f,-0.183395252f,-0.323560715f,-0.174188927f,0.449960142f};
constant float b2[4] = {-0.221148476f,0.0344733335f,0.103369959f,-0.00241976138f};

struct Info { uint2 size; uint2 unused; };
struct LK { float2 displacement; float3 xx_yy_xy; float drift; };
struct Local { float2 small, wide; float3 tensor; float3 costs; float drift, grain; };

constexpr sampler bilinear(coord::normalized,filter::linear,address::clamp_to_edge);
constexpr sampler pixelLinear(coord::pixel,filter::linear,address::clamp_to_edge);

inline float2 lum(texture2d<float> tex, float2 p) {
    return tex.sample(pixelLinear,p).xy;
}
inline float2 channel(float2 p, bool reverse) {
    return reverse ? p.yx : p;
}
inline float2 vdir(float4 pix, bool reverse) {
    return reverse ? pix.zw : pix.xy;
}
inline float2 masklift(float2 v, float k) { return clamp(v,-k,k); }

inline LK solve(texture2d<float> l, float2 p, float2 init, float spacing, bool reverse) {
    float2 gradient=0, diag=0, rhs=0;
    float xy=0., sum=0.;
    for (int y=-1; y<=1; y++) for (int x=-1; x<=1; x++) {
        float2 a=p+float2(x,y)*spacing, b=a+init;
        float d=channel(lum(l,a),reverse).x-channel(lum(l,b),reverse).y;
        const float2 hx=float2(1,0),hy=float2(0,1);
        float2 ix=(lum(l,a+hx)-lum(l,a-hx));
        float2 iy=(lum(l,a+hy)-lum(l,a-hy));
        float2 jx=(lum(l,b+hx)-lum(l,b-hx));
        float2 jy=(lum(l,b+hy)-lum(l,b-hy));
        float2 grad=float2(channel(ix,reverse).x+channel(jx,reverse).y,
                           channel(iy,reverse).x+channel(jy,reverse).y)*.25f;
        gradient+=grad;
        diag+=grad*grad;
        xy+=grad.x*grad.y;
        rhs+=grad*d;
        sum+=d;
    }
    diag-=gradient*gradient*(1.f/9);
    xy-=gradient.x*gradient.y*(1.f/9);
    rhs-=gradient*sum*(1.f/9);
    float2 reg=diag+.00009;
    float det=max(reg.x*reg.y-xy*xy,1e-9f);
    LK result;
    result.displacement=masklift((reg.yx*rhs-xy*rhs.yx)/det,2.5f);
    result.xx_yy_xy=float3(diag,xy);
    result.drift=sum*(1.f/9);
    return result;
}

inline float cost(texture2d<float> l, float2 p, float2 delta, bool reverse) {
    float mean=0, ss=0;
    for (int y=-1; y<=1; y++) for (int x=-1; x<=1; x++) {
        float2 a=p+float2(x,y)*3.0;
        float d=channel(lum(l,a),reverse).x-channel(lum(l,a+delta),reverse).y;
        mean+=d;ss+=d*d;
    }
    return sqrt(max((ss-mean*mean*(1.f/9))*(1.f/9),0.f));
}

inline float2 median5(float2 a,float2 b,float2 c,float2 d,float2 e) {
    float2 lo=min(a,b), hi=max(a,b);
    float2 low=min(c,d), high=max(c,d);
    float2 u=min(hi,high);
    float2 v=max(lo,low);
    return clamp(e,min(u,v),max(u,v));
}

inline float sigmoid(float x) {
    return 1.f/(1.f+fast::exp(-x));
}

inline float2 estimate(texture2d<float> l,
                       texture2d<float> vectors,
                       float2 p, uint2 gid, uint2 size,
                       float4 basePair, float4 meanPair, float4 medianPair,
                       float4 nearE, float4 nearW, float4 nearN, float4 nearS,
                       bool reverse, float pairGain) {
    float2 original=vdir(basePair,reverse);
    LK first=solve(l,p,0,3.f,reverse);
    float2 small=first.displacement+solve(l,p,first.displacement,3.f,reverse).displacement;
    float2 wide=solve(l,p,0,7.f,reverse).displacement;
    float3 tensor=first.xx_yy_xy;
    float r0=cost(l,p,0,reverse);
    float rl=cost(l,p,small,reverse);
    float rb=cost(l,p,original,reverse);
    float2 wh=float2(vectors.get_width(),vectors.get_height());
    float2 cycle=original+vdir(vectors.sample(bilinear,(p+original)/(wh*4)),!reverse);
    float spread=length(vdir(nearE,reverse)-original)+length(vdir(nearW,reverse)-original)
                +length(vdir(nearN,reverse)-original)+length(vdir(nearS,reverse)-original);
    float2 g=max(tensor.xy,0.f);
    float2 cond=max(g-tensor.z*tensor.z/(g.yx+.00009f),0.f);
    float2 pairAt=l.read(gid*4).xy;
    bool interior=all(p-.5f>7.f)&&all(p-.5f<float2(size)-8.f);
#if CINEMA_VERSION == 2
    float2 priorDelta=solve(l,p,original,3.f,reverse).displacement;
    float rbd=cost(l,p,original+priorDelta,reverse);
#endif
    float data[CINEMA_INPUT] = {
        original.x*.25f, original.y*.25f, small.x*.25f, small.y*.25f,
        vdir(meanPair,reverse).x*.25f, vdir(meanPair,reverse).y*.25f,
        vdir(medianPair,reverse).x*.25f,vdir(medianPair,reverse).y*.25f,
        r0*24,rl*24,rb*24,sqrt(g.x)*4,sqrt(g.y)*4,tensor.z*10,sqrt(cond.x)*4,sqrt(cond.y)*4,
        cycle.x*.25f,cycle.y*.25f,spread*.0625f,wide.x*.25f,wide.y*.25f,
        abs(pairAt.x-pairAt.y)*16,first.drift*18,float(interior),
#if CINEMA_VERSION == 2
        priorDelta.x*.25f,priorDelta.y*.25f,rbd*24,
#endif
    };
    for (uint i=0;i<CINEMA_INPUT;i++) data[i]=clamp(data[i],-6.0f,6.0f);
    float h1[CINEMA_HIDDEN],h2[CINEMA_HIDDEN];
    for (uint j=0;j<CINEMA_HIDDEN;j++) {
        float v=b0[j];
        for (uint i=0;i<CINEMA_INPUT;i++) v+=data[i]*w0[j*CINEMA_INPUT+i];
        h1[j]=max(0.,v);
    }
    for (uint j=0;j<CINEMA_HIDDEN;j++) {
        float v=b1[j];
        for (uint i=0;i<CINEMA_HIDDEN;i++) v+=h1[i]*w1[j*CINEMA_HIDDEN+i];
        h2[j]=max(0.,v);
    }
    float4 z=float4(b2[0],b2[1],b2[2],b2[3]);
#if CINEMA_VERSION == 2
    float z5=b2[4];
#endif
    for (uint i=0;i<CINEMA_HIDDEN;i++) {
#if CINEMA_VERSION == 2
        z5+=h2[i]*w2[4*CINEMA_HIDDEN+i];
#endif
        z+=h2[i]*float4(w2[i],w2[CINEMA_HIDDEN+i],w2[2*CINEMA_HIDDEN+i],w2[3*CINEMA_HIDDEN+i]);
    }
    float2 local=mix(small,wide,sigmoid(z.y));
#if CINEMA_VERSION == 2
    float2 prior=original+sigmoid(z5)*priorDelta;
    float2 delta=(prior-original)+sigmoid(z.x)*(local-prior)+.65f*tanh(z.zw);
#else
    float2 delta=sigmoid(z.x)*(local-original)+.8f*tanh(z.zw);
#endif
    float gain=CINEMA_MODEL_GAIN*pairGain;
#if CINEMA_PROTECT >= 1
    // High-frequency content and textures on fast motion can make a local
    // linear solve appear plausible even when the baseline finds a much
    // stronger correspondence. Require a competitive local match.
    float strength=smoothstep(.012f,.06f,r0);
    float preferOriginal=smoothstep(.12f,.65f,(rl-rb)/max(.016f,r0));
    gain*=1-strength*preferOriginal;
#endif
#if CINEMA_PROTECT >= 3
    float benefit=(rb-rl)/max(.01f,r0);
    float colorEvidence=smoothstep(-.32f,.0f,benefit);
    gain*=mix(.36f,1.f,colorEvidence);
#endif
#if CINEMA_PROTECT >= 2
    float priorSpeed=length(vdir(meanPair,reverse));
    float motionScale=smoothstep(4.5f,10.5f,priorSpeed);
    float poorLocal=smoothstep(.035f,.075f,rl);
    gain*=1-motionScale*poorLocal;
#endif
    return original+gain*delta;
}

#if CINEMA_LINE
// The long profile provides only motion normal to the line. Compare against
// the local solution. In mode 3 bound tangential drift on supported lines.
inline float2 lineCorrection(texture2d<float> luma, float2 p, float2 prior,
                             float4 sx, float4 sy, bool reverse) {
    bool horizontal=sy.y>sx.y;
    float4 match=horizontal?sy:sx;
    const float2 n=horizontal?float2(0,1):float2(1,0), t=n.yx;
    float delta=match.x+dot(match.zw,p/float2(luma.get_width(),luma.get_height())-.5f);
    const float shift=reverse?-delta:delta;
    float2 target=prior+n*(shift-dot(prior,n));
#if CINEMA_LINE == 3
    target=shift*n+t*clamp(dot(prior,t),-4.f,4.f);
#endif
    float2 energy=0;
    constexpr float minEnergy=.003f;
    float e0=0,e1=0, ea=0,eb=0,ab=0;
    for (int j=-1;j<=1;++j) for(int i=-2;i<=2;++i) {
        float2 x=p+float(j)*4.f*t+float(i)*2.f*n;
        float2 sa=lum(luma,x+n)-lum(luma,x-n);
        float2 ta=lum(luma,x+t)-lum(luma,x-t);
        float a=channel(sa,reverse).x, at=channel(ta,reverse).x;
        float2 y=x+target, z=x+prior;
        float b=channel(lum(luma,y+n)-lum(luma,y-n),reverse).y;
        float c=channel(lum(luma,z+n)-lum(luma,z-n),reverse).y;
        e0+=(a-c)*(a-c);e1+=(a-b)*(a-b);
        ea+=a*a;eb+=b*b;ab+=a*b;
        energy+=float2(a*a,at*at);
    }
    float anisotropy=smoothstep(.55f,1.85f,energy.x/max(minEnergy,energy.y));
    float corr=ab*rsqrt(max(ea*eb,1e-7f));
    float better=smoothstep(.04f,.38f,(e0-e1)/max(minEnergy,e0));
#if CINEMA_LINE == 2 || CINEMA_LINE == 3
    // Similar costs can occur when a local vector locks on to an adjacent
    // identical slat. Trust a supported long profile only on strong lines.
    float edge=smoothstep(.0025f,.016f,min(ea,eb));
    float matchQuality=smoothstep(.03f,.56f,corr);
    float gain=match.y*anisotropy*edge*matchQuality*mix(.92f,1.f,better);
#else
    float gain=match.y*anisotropy*smoothstep(.40f,.76f,corr)*better;
#endif
    return mix(prior,target,gain);
}
#endif

kernel void refineCinemaFlow(constant Info &info [[buffer(0)]],
                      texture2d<float> vectors [[texture(0)]],
                      texture2d<float> luma [[texture(1)]],
                      texture2d<float,access::write> nextVectors [[texture(2)]],
#if CINEMA_GATE
                      texture2d<float,access::read> gate [[texture(3)]],
#endif
#if CINEMA_LINE
                      texture2d<float,access::read> cinemaLines [[texture(4)]],
#endif
                      uint2 gid [[thread_position_in_grid]]) {
    uint2 maxId=uint2(vectors.get_width(),vectors.get_height())-1u;
    if (any(gid>maxId)) return;
    float4 c=vectors.read(gid);
    float pairGain=1;
#if CINEMA_GATE
    pairGain=gate.read(uint2(0)).x;
#endif
#if CINEMA_LINE
    const float4 sx=cinemaLines.read(uint2(0,0)),sy=cinemaLines.read(uint2(1,0));
    bool lineMatch=max(sx.y,sy.y)>.006f;
#else
    const bool lineMatch=false;
#endif
    if (c.x>=16384.0 || (pairGain<=.0001f && !lineMatch)) {
        nextVectors.write(c,gid);
        return;
    }
    uint2 lo=uint2(max(int2(gid)-1,int2(0))), hi=min(gid+1,maxId);
    float4 e=vectors.read(uint2(hi.x,gid.y));
    float4 w=vectors.read(uint2(lo.x,gid.y));
    float4 n=vectors.read(uint2(gid.x,lo.y));
    float4 s=vectors.read(uint2(gid.x,hi.y));
    float4 a=(c+e+w+n+s+vectors.read(lo)+vectors.read(hi)
         +vectors.read(uint2(lo.x,hi.y))+vectors.read(uint2(hi.x,lo.y)))*(1.f/9);
    float4 m=float4(median5(c.xy,e.xy,w.xy,n.xy,s.xy),median5(c.zw,e.zw,w.zw,n.zw,s.zw));
    float2 p=min(float2(gid)*4+2.0f,float2(info.size)-.5f);
    float2 f=c.xy,b=c.zw;
    if (pairGain>.0001f) {
        f=estimate(luma,vectors,p,gid,info.size,c,a,m,e,w,n,s,false,pairGain);
        b=estimate(luma,vectors,p,gid,info.size,c,a,m,e,w,n,s,true,pairGain);
    }
#if CINEMA_LINE
    if (lineMatch) {
        f=lineCorrection(luma,p,f,sx,sy,false);
        b=lineCorrection(luma,p,b,sx,sy,true);
    }
#endif
    nextVectors.write(float4(f,b),gid);
}
