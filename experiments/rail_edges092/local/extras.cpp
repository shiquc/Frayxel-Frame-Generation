#define FX_RAIL_LOCAL
#include "../bench.cpp"

// Analytical foreground and background moving at different rates. The
// slanted fence occupies only part of the screen. The marker is fixed.
Input layers(int n,int style,double velocity,const Input* video=nullptr,Bytes* mask=nullptr) {
    Input in{800,448};
    in.pixels.resize(in.stride()*(n+1));
    if(mask) mask->resize(in.stride()*(n+1)/3);
    const double slope[]={.035,-.12,.22,-.04};
    const double spacing[]={7.5,13.,10.,17.};
    const double width[]={.9,1.6,1.15,2.4};
    #pragma omp parallel for num_threads(4)
    for(int frame=0;frame<=n;frame++) {
        double t=frame-.5*n;
        for(int y=0;y<in.height;y++) for(int x=0;x<in.width;x++) {
            double b=x+.32*t*velocity;
            double bg=113.+31.*std::sin(.039*b+.084*y)+20.*std::sin(.173*b-.094*y);
            double u=x-t*velocity;
            double v=y-211.-slope[style]*(u-400.);
            double s=spacing[style];
            double k=std::round((u+.05*v)/s);
            double d=std::abs(u+.05*v-s*k-.65*std::sin(k*1.76));
            double bar=width[style]-d;
            double cross=1.6-std::abs(std::abs(v)-49.);
            double alpha=std::clamp(std::min(52.-std::abs(v),std::max(bar,cross))+.5,0.,1.);
            double rail=style==3?183.+23.*std::cos(2.7*k):41.+13.*std::cos(2.7*k);
            double value=bg+alpha*(rail-bg);
            // An opaque moving post passes in front of the rail.
            bool post=std::abs(x-(.6*in.width-.65*t*velocity))<24. && y>115 && y<324;
            if(post)
                value=148+32*std::sin(.06*y);
            // Fixed HUD-like square, same scoring mask as the earlier experiment.
            bool marker=x<96 && y>135 && y<225;
            if(marker) value=((x/6+y/5)%2)?223:33;
            auto index=frame*in.stride()+3*(y*in.width+x);
            if(mask) (*mask)[index/3]=marker?3:post?2:alpha>=.5?1:0;
            for(int channel=0;channel<3;channel++) {
                double v0=value;
                if(video && !marker && !post) {
                    int idx=3*((y+320)*video->width+x+560)+channel;
                    v0=rail*alpha+(1-alpha)*video->at(24+frame)[idx];
                }
                in.pixels[index+channel]=uint8_t(std::round(v0));
            }
        }
    }
    return in;
}
void stressCases(Run& run,std::ostream& csv) {
    csv<<"scene,n,start,j,version,full,edge16,edge80,box,pixels,strip,gradient,temporal,edgeTime,changed,fixed\n";
    const double velocity[]={.85,-1.85,3.45,-7.35};
    for(int s=0;s<4;s++) for(int v=0;v<4;v++) for(int n:{2,4,6}) {
        Clip c{"overlay-"+std::to_string(s)+"-"+std::to_string(v),n,0,62,800,354};
        auto in=layers(n,s,velocity[v]);
        test(run,csv,c,n,in,n);
    }
}

void masked(Run& run,std::ostream& csv,const fs::path& dir,const std::string& mode) {
    csv<<"background,style,velocity,n,j,version,rails,border,post,fixed,full,area,rimArea,changed\n";
    const double velocity[]={.85,-1.85,3.45,-7.35};
    std::vector<std::string> sources={"plain","f126878_532","s196949_670"};
    if(mode=="screen") sources={"f126878_532","s196949_670"};
    if(mode=="reserve") sources={"c191705_654","s207921_1160","c374417_870"};
    for(auto& source:sources) {
        bool plain=std::string(source)=="plain";
        auto video=plain?Input{}:load(dir/(std::string(source)+".rgb"),120);
        for(int s=0;s<4;s++) for(int v=0;v<4;v++) for(int n:{2,4,6}) {
            if(mode=="screen" && (s==3 || v==3 || (s!=0 && n==4))) continue;
            Bytes mask,base,other;
            auto in=layers(n,s,velocity[v],plain?nullptr:&video,&mask);
            for(size_t id=0;id<run.shaders.size();id++) {
                Bytes& out=id?other:base;
                run.render(id,in,0,n,out);
                for(int j=1;j<n;j++) {
                    Count sums[4]{},border=0,total=0,changed=0,pixels=0,rim=0;
                    const auto* ref=in.at(j);
                    for(int p=0;p<in.width*in.height;p++) {
                        int tag=mask[j*in.width*in.height+p];
                        int offset=(j-1)*int(in.stride())+3*p;
                        int err=0;
                        for(int ch=0;ch<3;ch++) err+=std::abs(int(out[offset+ch])-ref[3*p+ch]);
                        total+=err;
                        sums[tag]+=err;
                        if(tag==1) {
                            pixels++;
                            int x=p%in.width;
                            if(x<16 || x>=in.width-16) {rim++;border+=err;}
                            changed+=std::memcmp(&out[offset],&base[offset],3)!=0;
                        }
                    }
                    csv<<source<<","<<s<<","<<velocity[v]<<","<<n<<","<<j<<","<<run.shaders[id].first
                       <<","<<sums[1]<<","<<border<<","<<sums[2]<<","<<sums[3]<<","<<total
                       <<","<<pixels<<","<<rim<<","<<changed<<"\n";
                }
            }
        }
        csv.flush();
    }
}
void animations(Run& run,std::ostream& csv,const fs::path& root) {
    // A 13-frame interval containing the known regression at source frame 701.
    // Keep the whole annotated strip in the crop, including its right edge.
    if(run.shaders.size()!=3) throw std::runtime_error("Expected original candidate followed by shield");
    auto in=load(root/"s196949_670.rgb",120);
    const int x0=1596,y0=386,w=324,h=160;
    csv<<"n,frame,x,y,w,h,base,first,shield,pixels\n";
    for(int n:{2,4,6}) {
        Bytes out[3];
        auto file=root/("compare"+std::to_string(n)+".raw");
        std::ofstream f(file,std::ios::binary);
        f.exceptions(std::ios::badbit|std::ios::failbit);
        for(int j=24;j<=36;j++) {
            if(j%n==0 && j<36) for(int id=0;id<3;id++) run.render(id,in,j,n,out[id]);
            const uint8_t* ref=in.at(j);
            csv<<n<<','<<670+j<<','<<x0<<','<<y0<<','<<w<<','<<h;
            int pixels=0;
            for(int id=0;id<4;id++) {
                auto frame=(id==3 || j%n==0)?ref:out[id].data()+(j%n-1)*in.stride();
                Count e=0;
                pixels=0;
                for(int y=y0;y<y0+h;y++) {
                    f.write((const char*)frame+3*(y*1920+x0),3*w);
                    for(int x=x0;x<x0+w;x++) {
                        if(x<1612 || x>1912 || std::abs((y-440)*75-10*(x-1612))>2700) continue;
                        int offset=3*(y*1920+x);
                        for(int i=0;i<3;i++) e+=std::abs(int(frame[offset+i])-int(ref[offset+i]));
                        pixels++;
                    }
                }
                if(id<3) csv<<','<<e;
            }
            csv<<','<<pixels<<'\n';
        }
    }
}
// Count actual branch eligibility independently of the RGB error. The
// benchmark doesn't include this readback in the timing interval.
void timeActivity(Run& run,std::ostream& csv,const fs::path& root) {
    auto& gpu=*run.gpu;
    Texture src(gpu.device.Get(),2,9,LineFlow::format,0);
    Bytes out;
    csv<<"scene,version,n,i,start,gate,flow0,fusion0,flow1,fusion1\n"<<std::setprecision(10);
    for(int clip:{1,0}) {
        const auto& c=clips[clip];
        auto in=load(root/"rail-trigger092"/(c.name+".npy"),c.length);
        for(int n:{2,4,6}) for(int i=-12;i<100;i++) {
            int start=i<0?0:(i*7)%55;
            FxTiming t[2];
            for(int k=0;k<2;k++) {
                int side=k^(i&1);
                t[side]=run.render(side?2:0,in,start,n,out,true);
            }
            if(i<0) continue;
            if(t[0].flow_ms<0 || t[1].flow_ms<0) throw std::runtime_error("Missing timestamp");
            // Repeat the candidate after recording the pair. When the baseline
            // ran second, the original W channels no longer carry the veto.
            if((i&1)!=0) run.render(2,in,start,n,out);
            gpu.ctx->CopyResource(src.resource.Get(),gpu.lines->matches.resource.Get());
            Readback rd(gpu.ctx.Get(),src.resource.Get());
            const auto* data=(const uint16_t*)rd.mapped.pData;
            using DirectX::PackedVector::XMConvertHalfToFloat;
            float gate=1-std::max(XMConvertHalfToFloat(data[3]),XMConvertHalfToFloat(data[7]));
            if(data[1] || data[5]) gate=0;
            csv<<c.name<<",light,"<<n<<","<<i<<","<<start<<","<<gate<<","
               <<t[0].flow_ms<<","<<t[0].fusion_ms<<","<<t[1].flow_ms<<","<<t[1].fusion_ms<<"\n";
        }
        csv.flush();
    }
}

// Unscaled four-way comparisons, optionally with the true synthetic masks.
void sampleFrames(Run& run,std::ostream& csv,const fs::path& dir,const fs::path& argvRoot) {
    struct Pick {std::string name; int style; double speed; int n,j;};
    const Pick picks[]={
        {"s196949_670",0,-1.85,2,1},
        {"s196949_670",3,-1.85,6,1},
        {"c191705_654",3,-1.85,6,1},
        {"s196949_670",-1,0,4,31},
        {"s196949_670",-1,0,6,31},
        {"c374417",-1,0,2,31}
    };
    csv<<"scene,style,speed,n,j,base,shield,light,w,h,pixels\n";
    int index=0;
    for(auto& p:picks) {
        bool overlay=p.style>=0;
        bool metal=p.name=="c374417";
        Input src=metal?load(argvRoot/"rail-trigger092/c374417.npy",120):
                        load(dir/(p.name+".rgb"),120);
        Bytes mask;
        auto in=overlay?layers(p.n,p.style,p.speed,&src,&mask):std::move(src);
        int n=p.n,j=p.j,start=j-j%n;
        int x0=overlay?0:metal?0:1596;
        int y0=overlay?44:metal?156:386;
        int w=overlay?800:metal?720:324,h=overlay?336:metal?188:160;
        csv<<p.name<<","<<p.style<<","<<p.speed<<","<<n<<","<<j;
        auto path="sample"+std::to_string(index++)+".rgbm";
        std::ofstream f(dir/path,std::ios::binary);
        f.exceptions(std::ios::failbit|std::ios::badbit);
        Bytes region;
        int pixels=0;
        for(int y=y0;y<y0+h;y++) for(int x=x0;x<x0+w;x++) {
            int tag;
            if(overlay) tag=mask[j*in.width*in.height+y*in.width+x];
            else {
                auto m=metal?clips[0].marks[0]:nine[2].marks[0];
                tag=x>=4*m.x && x<=4*m.z &&
                    std::abs((y-4*m.y)*(m.z-m.x)-(m.w-m.y)*(x-4*m.x))<=4*m.r*(m.z-m.x);
            }
            region.push_back(uint8_t(tag));
            pixels+=tag==1;
        }
        const uint8_t* ref=in.at(j);
        for(int id=0;id<4;id++) {
            Bytes out;
            if(id!=3) run.render(id,in,start,n,out);
            auto data=id==3?ref:out.data()+(j-start-1)*in.stride();
            Count err=0;
            for(int y=y0;y<y0+h;y++) {
                int k=3*(y*in.width+x0);
                f.write((const char*)data+k,3*w);
                for(int x=0;x<w;x++) if(region[(y-y0)*w+x]==1)
                    for(int ch=0;ch<3;ch++) err+=std::abs(int(data[k+3*x+ch])-ref[k+3*x+ch]);
            }
            if(id<3) csv<<","<<err;
        }
        f.write((const char*)region.data(),region.size());
        csv<<","<<w<<","<<h<<","<<pixels<<"\n";
    }
}

int main(int argc,char** argv) try {
    if(argc<8) throw std::runtime_error("extras mode adapter tier cache csv candidate.cso shield.cso");
    std::string mode=argv[1];
    Run run(std::stoi(argv[2]),std::stoi(argv[3]),argc,argv);
    std::ofstream csv(argv[5]);
    csv.exceptions(std::ios::badbit|std::ios::failbit);
    if(mode=="pair") {
        fs::path dir=argv[4];
        Bytes tags;
        auto video=load(dir/"c191705_654.rgb",120);
        auto in=layers(6,3,-1.85,&video,&tags);
        std::ofstream file(dir/"reserve.raw",std::ios::binary);
        file.exceptions(std::ios::failbit|std::ios::badbit);
        for(int frame:{0,6,1}) file.write((const char*)in.at(frame),in.stride());
        file.write((const char*)tags.data()+in.stride()/3,in.stride()/3);
        csv<<"width,height,n,j\n800,448,6,1\n";
    }
    else if(mode=="activity") timeActivity(run,csv,argv[4]);
    else if(mode=="pictures") sampleFrames(run,csv,fs::path(argv[5]).parent_path(),argv[4]);
    else if(mode=="layers") stressCases(run,csv);
    else if(mode=="masked" || mode=="screen" || mode=="reserve") masked(run,csv,argv[4],mode);
    else if(mode=="movie") animations(run,csv,argv[4]);
    else throw std::runtime_error("Unknown mode");
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
