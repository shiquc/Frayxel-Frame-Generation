// Offline search using only the two endpoints. Short connected edge chains vs square controls.
#include <algorithm>
#include <cmath>
#include <vector>
#include <cstdint>
using namespace std;
struct Node {int x,y,idx; float nx,ny;};
inline int color(const uint8_t *a,const uint8_t *b){
    return abs(a[0]-b[0])+abs(a[1]-b[1])+abs(a[2]-b[2]);
}
struct Site {int offset; float nx,ny;};
extern "C" __declspec(dllexport) void search(const uint8_t *a,const uint8_t *b,
 const uint8_t *edge,const float *na,const float *nb,int w,int h,const int *paths,
 const int *anchor,int size,int radius,int *results) {
    const int margin=11;
    vector<vector<Node>> rows(h);
    for(int y=margin;y<h-margin;++y) for(int x=margin;x<w-margin;++x){
        int p=y*w+x;
        if(edge[p])rows[y].push_back({x,y,p,nb[p*2],nb[p*2+1]});
    }
    for(int k=0;k<size;++k){
        int i=anchor[k],x=i%w,y=i/w;
        float nx=na[i*2],ny=na[i*2+1];
        int *out=results+8*k;
        Site shapes[2][9];
        for(int j=0;j<9;++j){
            int v=paths[k*9+j];
            shapes[0][j]={v-i,na[2*v],na[2*v+1]};
            int f=((j%3)-1)*6+((j/3)-1)*6*w;
            shapes[1][j]={f,na[2*(i+f)],na[2*(i+f)+1]};
        }
        int scores[2]={INT32_MAX,INT32_MAX},win[2]={-1,-1};
        for(int t=max(margin,y-radius);t<=min(h-margin-1,y+radius);++t){
            const auto& row=rows[t];
            auto first=lower_bound(row.begin(),row.end(),x-radius,[](const Node& r,int m){return r.x<m;});
            for(auto it=first;it!=row.end()&&it->x<=x+radius;++it){
                if(nx*it->nx+ny*it->ny<.60f) continue;
                const int dest=it->idx;
                const int penalty=(abs(x-it->x)+abs(y-t))/4;
                for(int mode=0;mode<2;++mode){
                    int score=penalty;
                    for(int j:{4,2,6,0,8,1,7,3,5}){
                        Site s=shapes[mode][j];
                        const int p=i+s.offset,q=dest+s.offset;
                        const int ds=int(roundf(s.nx))+w*int(roundf(s.ny));
                        const int c=color(a+3*p,b+3*q)+color(a+3*(p+ds),b+3*(q+ds))
                                    +color(a+3*(p-ds),b+3*(q-ds));
                        score+=min(c,396);
                        if(score>=scores[mode])break;
                    }
                    if(score<scores[mode]){scores[mode]=score;win[mode]=dest;}
                }
            }
        }
        for(int mode=0;mode<2;++mode){
            int p=win[mode];
            out[4*mode]=p<0?0:p%w-x;
            out[4*mode+1]=p<0?0:p/w-y;
            out[4*mode+2]=scores[mode];
            out[4*mode+3]=p>=0;
        }
    }
}
