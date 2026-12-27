// Endpoint reconstruction using independent SDK motion. No reference images.
#include <cmath>
#include <algorithm>
#include <cstdint>
using namespace std;
struct Acc {float w,absmax,ww,r,g,b;};
static_assert(sizeof(Acc)==24);
extern "C" __declspec(dllexport) void back(const uint8_t *src,const uint8_t *mid,const float *flow,
    int w,int h,int stride,int channel,float t,Acc *out){
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        int i=y*w+x;
        const float *v=flow+4*(y*stride+x)+channel;
        float u=x+t*v[0],z=y+t*v[1];
        if(!(u>=0&&z>=0&&u<=w-1&&z<=h-1))continue;
        int l=int(u),r=min(w-1,l+1),top=int(z),bot=min(h-1,top+1);
        float dx=u-l,dy=z-top;
        int p[]={top*w+l,top*w+r,bot*w+l,bot*w+r};
        float c[]={(1-dx)*(1-dy),dx*(1-dy),(1-dx)*dy,dx*dy};
        float e[3];
        for(int k=0;k<3;k++){
            e[k]=c[0]*mid[3*p[0]+k]+c[1]*mid[3*p[1]+k]+c[2]*mid[3*p[2]+k]+c[3]*mid[3*p[3]+k]-src[3*i+k];
        }
        float m=max(abs(e[0]),max(abs(e[1]),abs(e[2])));
        for(int q=0;q<4;++q){
            if(!c[q])continue;
            Acc& a=out[p[q]];
            a.w+=c[q];a.absmax+=c[q]*m;
            a.ww+=c[q]*c[q];a.r+=c[q]*e[0];a.g+=c[q]*e[1];a.b+=c[q]*e[2];
        }
    }
}
// Same first-minimum collision rule and threshold as the previous test.
extern "C" __declspec(dllexport) void choose(const int *idx,const int *rgb,const int *cost,
    int n,int *best,uint8_t *out){
    for(int i=0;i<n;++i){
        int p=idx[i];
        if(cost[i]<best[p]){
            best[p]=cost[i];
            for(int k=0;k<3;++k)out[3*p+k]=(uint8_t)rgb[3*i+k];
        }
    }
}
