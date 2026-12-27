#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
using namespace std;
using u8=uint8_t;
using ll=int64_t;
struct Hit {int best; int cost; int rgb;};
struct Bin {Hit hit[8];};
inline int peak(int r,int g,int b){return max(abs(r),max(abs(g),abs(b)));}
inline int error(int r,int g,int b){return r*r+g*g+b*b;}
extern "C" __declspec(dllexport) void evaluate(const u8 *base,const u8 *truth,int w,int h,
    const int *boxes,int nz,const int *groups,int ng,const int *sizes,const int **indices,
    const int **colors,const int **costs,ll *out,u8 *images){
    vector<int> ids(w*h,-1),positions;
    int total=0;
    for(int j=0;j<8;++j)total+=sizes[j];
    positions.reserve(min(w*h,total));
    for(int j=0;j<8;++j) for(int i=0;i<sizes[j];++i){
        int p=indices[j][i];
        if(ids[p]<0){ids[p]=int(positions.size());positions.push_back(p);}
    }
    vector<Bin> bins(positions.size());
    for(int j=0;j<8;++j){
        for(int i=0;i<sizes[j];++i){
            int p=indices[j][i],cost=costs[j][i]+1;
            Hit& e=bins[ids[p]].hit[j];
            const int *c=colors[j]+3*i;
            const u8 *t=truth+3*p;
            int err=error(c[0]-t[0],c[1]-t[1],c[2]-t[2]);
            // The oracle records a minimum. Source collisions in the blind branch use endpoint cost only.
            if(!e.cost||err<e.best)e.best=err;
            if(!e.cost||cost<e.cost){
                e.cost=cost;
                e.rgb=c[0]+256*c[1]+65536*c[2];
            }
        }
    }
    for(int z=0;z<nz;++z){
        const int *box=boxes+4*z;
        ll *rows=out+z*ng*16;
        for(int by=box[1];by<box[1]+box[3];by+=8)for(int bx=box[0];bx<box[0]+box[2];bx+=8){
            int sums[8]={};
            int bottom=min(box[1]+box[3],by+8),right=min(box[0]+box[2],bx+8);
            for(int y=by;y<bottom;++y)for(int x=bx;x<right;++x){
                int p=y*w+x;
                const u8 *b=base+3*p,*t=truth+3*p;
                int old=error(b[0]-t[0],b[1]-t[1],b[2]-t[2]);
                int oldp=peak(b[0]-t[0],b[1]-t[1],b[2]-t[2]);
                int idx=ids[p];
                rows[0]+=old;rows[1]+=oldp>32;
                if(idx<0)continue;
                const Hit *hits=bins[idx].hit;
                int gain[8],err[8],maxerr[8];
                for(int j=0;j<8;++j){
                    Hit e=hits[j];
                    gain[j]=e.cost?max(0,old-e.best):0;
                    if(!e.cost)continue;
                    int r=(e.rgb&255)-t[0],g=((e.rgb>>8)&255)-t[1],bl=(e.rgb>>16)-t[2];
                    err[j]=error(r,g,bl);maxerr[j]=peak(r,g,bl);
                    sums[j]+=old-err[j];
                }
                int reference=0;
                for(int m=0;m<ng;++m){
                    ll *row=rows+16*m;
                    int best=0,bc=1000000,winner=-1;
                    for(int l=0;l<4;++l){
                        int j=groups[m*4+l];
                        if(j<0)break;
                        if(!hits[j].cost)continue;
                        best=max(best,gain[j]);
                        if(hits[j].cost<bc){bc=hits[j].cost;winner=j;}
                    }
                    if(m==5)reference=best;
                    if(m==6){row[14]+=max(0,best-reference);row[15]+=max(0,reference-best);}
                    if(winner<0)continue;
                    row[2]++;row[3]+=old;row[4]+=best;row[5]+=best>0;
                    row[6]+=old-err[winner];
                    if(bc<=161){
                        row[7]+=old-err[winner];
                        row[8]+=oldp>32&&maxerr[winner]<=16;
                        row[9]+=oldp<=16&&maxerr[winner]>32;
                        row[10]+=err[winner]<old;
                        row[11]+=err[winner]>old;
                        int rgb=hits[winner].rgb;
                        row[12]+=rgb!=b[0]+256*b[1]+65536*b[2];
                        if(images&&z>0&&(m==5||m==6)){
                            u8 *a=images+3*(p+w*h*(m-5));
                            a[0]=u8(rgb);a[1]=u8(rgb>>8);a[2]=u8(rgb>>16);
                        }
                    }
                }
            }
            for(int m=0;m<ng;++m){
                int best=0;
                for(int l=0;l<4;++l){
                    int j=groups[4*m+l];if(j<0)break;
                    best=max(best,sums[j]);
                }
                rows[16*m+13]+=best;
            }
        }
        for(int m=1;m<ng;++m){
            rows[16*m]=rows[0];rows[16*m+1]=rows[1];
        }
    }
}
