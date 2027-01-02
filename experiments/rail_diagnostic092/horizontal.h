// Offline candidate generator, receives only two source RGB planes.
// Each row profile pools gradients over a short vertical span.
struct Match {
    float dx=0, peak=-2, margin=0, contrast=0;
};
using Matches=std::vector<std::array<Match,2>>;
Matches horizontal(int w,int h,const uint8_t* a,const uint8_t* b){
    const int cols=(w+15)/16, rows=(h+15)/16;
    Matches matches(cols*rows);
    #pragma omp parallel for num_threads(4)
    for(int gy=0;gy<rows;gy++){
        int y=std::min(h-1,gy*16+8);
        std::vector<float> gradients[2];
        for(int d=0;d<2;d++){
            const auto* data=d?b:a;
            auto& g=gradients[d];
            g.resize(w);
            for(int x=1;x<w-1;x++){
                int sum=0;
                for(int t=-6;t<=6;t+=3){
                    auto p=data+3*(std::clamp(y+t,0,h-1)*w+x);
                    sum+=int(p[3])+2*p[4]+p[5]-p[-3]-2*p[-2]-p[-1];
                }
                g[x]=sum*.05f;
            }
        }
        for(int gx=0;gx<cols;gx++){
            int x=std::min(w-1,gx*16+8);
            if(std::min({x,w-1-x,y,h-1-y})>=96)continue;
            for(int d=0;d<2;d++){
                const auto& src=gradients[d];
                const auto& tgt=gradients[1-d];
                auto& m=matches[gy*cols+gx][d];
                constexpr int radius=48;
                float scores[2*radius+1];
                int peak=0;
                for(int dx=-radius;dx<=radius;dx++){
                    float score=-2;
                    if(x+dx>=0 && x+dx<w){
                        int lo=std::max(1-std::min(x,x+dx),-19);
                        int hi=std::min(w-2-std::max(x,x+dx),19);
                        float xx=0,yy=0,xy=0;
                        for(int t=lo;t<=hi;t++){
                            float u=src[x+t],v=tgt[x+t+dx];
                            xx+=u*u; yy+=v*v; xy+=u*v;
                        }
                        if(hi-lo>=15 && std::min(xx,yy)>4*(hi-lo+1)){
                            score=xy/std::sqrt(xx*yy);
                            if(score>m.peak){
                                m.peak=score;
                                peak=dx;
                                m.contrast=std::sqrt(std::min(xx,yy)/(hi-lo+1));
                            }
                        }
                    }
                    scores[dx+radius]=score;
                }
                float alt=-2;
                for(int dx=-radius;dx<=radius;dx++)
                    if(std::abs(dx-peak)>2)alt=std::max(alt,scores[dx+radius]);
                m.margin=m.peak-alt;
                m.dx=float(peak);
                if(std::abs(peak)<radius){
                    float l=scores[peak+radius-1],r=scores[peak+radius+1];
                    if(std::min(l,r)>-2)
                        m.dx+=std::clamp(.5f*(r-l)/std::max(.001f,2*m.peak-r-l),-.5f,.5f);
                }
            }
        }
    }
    return matches;
}
Grid replaceHorizontal(const Grid& ranked,const Matches& m,int cols,bool strict){
    Grid out=ranked;
    int rows=int(m.size())/cols;
    for(int i=0;i<int(m.size());i++)for(int d=0;d<2;d++){
        Match candidate=m[i][d];
        auto& v=out[i].v[d];
        if(out[i].v[0].x>=16384 || candidate.peak<.70f || candidate.contrast<8 || std::abs(v.y)>1.25f)continue;
        if(strict){
            if(candidate.peak<.84f || candidate.margin<.10f || candidate.contrast<13)continue;
            int support=0;
            for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
                int x=i%cols+dx,y=i/cols+dy;
                if(x<0||x>=cols||y<0||y>=rows||(!dx&&!dy))continue;
                Match neighbor=m[y*cols+x][d];
                support+=neighbor.peak>.75f && std::abs(neighbor.dx-candidate.dx)<1.25f;
            }
            if(support<2)continue;
        }
        v={candidate.dx*.25f,0};
    }
    return out;
}
