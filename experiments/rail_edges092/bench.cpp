// Private D3D11 experiment. Keep the official motion pyramid and fusion passes.
#include "gpu.cpp"
#ifndef FX_EMBED_RANKED_FLOW
#error Build the ranked-flow bundle first
#endif
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <DirectXPackedVector.h>
namespace fs = std::filesystem;
using Bytes = std::vector<uint8_t>;
using Shader = ComPtr<ID3D11ComputeShader>;
using Context = std::unique_ptr<FxContext, decltype(&fxDestroy)>;
using Count = long long;
struct Mark { int x,y,z,w,r; };
struct Clip {
    std::string name;
    int length, left, top, right, bottom;
    Mark marks[3];
};
const Clip clips[] = {
    {"c374417",120,0,126,540,342,{{4,61,175,68,14},{4,58,188,66,16},{4,55,169,62,16}}},
    {"c191705",60,1160,305,1780,495,{{306,82,458,101,12},{309,81,448,102,13},{318,84,464,110,13}}},
    {"f126878",60,1260,416,1920,636,{{305,122,477,149,12},{300,120,478,148,12},{299,118,478,145,12}}},
    {"s207921",60,0,360,700,726,{{3,142,192,118,18},{4,155,207,121,18},{2,164,189,111,19}}}
};
const Clip nine[] = {
    {"f126878_532",120,1240,428,1920,660,{{273,119,316,122,6},{286,122,477,145,10},{285,121,477,151,11}}},
    {"c374417_420",120,625,229,1900,676,{{188,82,257,103,15},{210,81,378,132,20},{249,86,458,154,22}}},
    {"s196949_670",120,1450,352,1920,714,{{403,110,478,120,9},{395,115,478,125,9},{366,106,478,124,10}}},
    {"c191705_390",120,1310,263,1920,579,{{344,104,390,111,14},{361,104,476,117,16},{395,106,477,124,10}}},
    {"s196949_1300",120,1120,0,1920,606,{{305,132,478,147,13},{283,114,478,128,13},{285,101,478,117,14}}},
    {"c374417_870",120,1113,210,1920,668,{{282,116,478,129,12},{270,120,478,137,12},{284,125,478,146,13}}},
    {"c191705_654",120,0,214,620,408,{{2,86,174,72,10},{4,87,151,73,10},{2,85,168,70,10}}},
    {"s207921_1160",120,1100,40,1850,353,{{279,58,478,78,15},{278,62,427,68,15},{258,28,478,53,14}}},
    {"c96281_900",120,954,417,1406,845,{{255,110,280,116,7},{251,191,281,197,7},{249,195,282,203,8}}}
};
struct Input {
    int width, height;
    Bytes pixels;
    size_t stride() const { return size_t(width)*height*3; }
    const uint8_t* at(int j) const { return pixels.data()+stride()*j; }
};
Input load(const fs::path& path, int length) {
    std::ifstream f(path,std::ios::binary);
    std::string header;
    if(path.extension()==".npy") {
        std::getline(f,header);
        std::string shape="("+std::to_string(length+1)+", 1080, 1920, 3)";
        if(!f || header.size()!=127 || header.find(shape)==std::string::npos ||
           header.find("'|u1'")==std::string::npos || header.find("False")==std::string::npos)
            throw std::runtime_error("Expected contiguous RGB u8 NPY v1: "+path.string());
    }
    Input in{1920,1080};
    in.pixels.resize(in.stride()*(length+1));
    if(!f.read((char*)in.pixels.data(),in.pixels.size())) throw std::runtime_error("Truncated RGB");
    return in;
}
struct Pattern {
    std::string name;
    double spacing, width, travel, tilt;
    bool horizontal, partial, overlay;
};
const Pattern patterns[] = {
    {"upright",8,1.46,7.5,.012,false,false,false},
    {"reverse",10,1.72,-12.25,-.026,false,false,false},
    {"partial",9,1.3,8.75,.02,false,true,false},
    {"horizontal",11,1.8,-8.5,.015,true,false,false},
    {"narrow",6,1.05,-4.5,.009,false,false,false},
    {"oblique",13,1.7,14.25,.17,false,false,false},
    {"fast",12,1.4,-26,.012,false,false,false},
    {"overlay",8,1.46,7.5,.012,false,false,true},
    {"still",7,1.28,0,.01,false,false,false}
};
Input synth(const Pattern& s,int n,int phase) {
    Input in{640,360};
    in.pixels.reserve(in.stride()*(n+1));
    for(int i=0;i<=n;i++) for(int y=0;y<in.height;y++) for(int x=0;x<in.width;x++) {
        int a=s.horizontal?y:x,b=s.horizontal?x:y;
        double u=a+s.tilt*b-(double(i)/n-.5)*s.travel-phase*1.73;
        double k=std::round(u/s.spacing), d=std::abs(u-k*s.spacing-.88*std::sin(1.78*k));
        double alpha=std::clamp(s.width-d,0.,1.);
        double v=38+alpha*(117+50*std::cos(2.3*k)+15*std::sin(.03*b));
        if(s.partial && (y<104 || y>=232)) v=80+21*std::cos(.09*x+.06*y);
        if(s.overlay && x<96 && y>135 && y<225) v=((x/4+y/4)%2)?225:32;
        in.pixels.insert(in.pixels.end(),3,uint8_t(std::round(v)));
    }
    return in;
}
struct Run {
    Context gpu;
    std::vector<std::pair<std::string,Shader>> shaders;
    std::vector<Shader> consensus;
    Run(int adapter,int tier,int argc,char** argv) : gpu(fxCreate(FX_SHADER_STANDARD,adapter),fxDestroy) {
        if(!gpu || !fxUsesEmbeddedShaders(gpu.get()) || (tier==2 && !fx11::enableCompactLuma(gpu.get())))
            throw std::runtime_error(fxLastError());
        std::wcerr<<fxAdapter(gpu.get())<<L" tier "<<tier<<L"\n";
        gpu->resize(640,360,true);
        if(!gpu->lines || !gpu->refineMotion(true)) throw std::runtime_error("Missing line or ranked passes");
        shaders.push_back({"base",gpu->lines->correct});
        consensus.push_back(gpu->lines->consensus);
        for(int i=6;i<argc;i++) {
            std::ifstream f(argv[i],std::ios::binary);
            Bytes code((std::istreambuf_iterator<char>(f)),{});
            Shader shader;
            check(gpu->device->CreateComputeShader(code.data(),code.size(),nullptr,&shader),argv[i]);
            shaders.push_back({fs::path(argv[i]).stem().string(),shader});
            fs::path con=fs::path(argv[i]).replace_extension(".consensus.cso");
            if(fs::exists(con)) {
                std::ifstream stream(con,std::ios::binary);
                Bytes pass((std::istreambuf_iterator<char>(stream)),{});
                Shader reducer;
                check(gpu->device->CreateComputeShader(pass.data(),pass.size(),nullptr,&reducer),"Consensus");
                consensus.push_back(reducer);
            } else consensus.push_back(consensus[0]);
        }
    }
    Bytes a,b;
    static void expand(const uint8_t* src,Bytes& dst,size_t count) {
        dst.resize(count*4);
        for(size_t i=0;i<count;i++) {
            std::memcpy(&dst[4*i],src+i*3,3);
            dst[4*i+3]=255;
        }
    }
    FxTiming render(size_t id,const Input& in,int start,int n,Bytes& out,bool timed=false) {
        gpu->lines->correct=shaders.at(id).second;
        gpu->lines->consensus=consensus.at(id);
        out.resize((n-1)*in.stride());
        FxTiming t{};
        expand(in.at(start),a,in.stride()/3);
        expand(in.at(start+n),b,in.stride()/3);
        if(fxInterpolateRGB(gpu.get(),in.width,in.height,a.data(),b.data(),
                            n,out.data(),out.size(),timed?&t:nullptr))
            throw std::runtime_error(fxLastError());
        return t;
    }
};
void score(std::ostream& csv,const Clip& c,int start,int n,int j,const Input& in,
           const uint8_t* out,const uint8_t* base,const uint8_t* prev,int dt) {
    Mark m{};
    for(int k=1;k<=3;k++) if(start+j==((c.length*k/4)|1)) m=c.marks[k-1];
    const uint8_t* ref=in.at(start+j);
    const uint8_t* before=prev?in.at(start+j-dt):nullptr;
    Count full=0,inner=0,outer=0,box=0,strip=0,pixels=0,changed=0,grad=0,temporal=0,fade=0,fixed=0;
    bool overlay=c.name.find("overlay")==0;
    int w=in.width,h=in.height;
    #pragma omp parallel for num_threads(4) reduction(+:full,inner,outer,box,strip,pixels,changed,grad,temporal,fade,fixed)
    for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
        int idx=(y*w+x)*3;
        int d=std::min({x,y,w-x-1,h-y-1});
        bool roi=x>=c.left && x<c.right && y>=c.top && y<c.bottom;
        int e=0,g=0,t=0;
        for(int k=idx;k<idx+3;k++) {
            int v=int(out[k])-ref[k];
            e+=std::abs(v);
            if(roi) {
                if(x) g+=std::abs(v-(int(out[k-3])-ref[k-3]));
                if(y) g+=std::abs(v-(int(out[k-3*w])-ref[k-3*w]));
            }
            if(prev && (roi || d<80)) t+=std::abs(v-(int(prev[k])-before[k]));
        }
        changed+=(out[idx]!=base[idx] || out[idx+1]!=base[idx+1] || out[idx+2]!=base[idx+2]);
        full+=e;
        if(overlay && x<96 && y>135 && y<225) fixed+=e;
        if(d<80) {outer+=e;fade+=t;}
        if(d<16) inner+=e;
        if(roi) {box+=e;grad+=g;temporal+=t;}
        if(m.r && x>=4*m.x && x<=4*m.z &&
           std::abs((y-4*m.y)*(m.z-m.x)-(m.w-m.y)*(x-4*m.x))<=4*m.r*(m.z-m.x)) {
            strip+=e; pixels++;
        }
    }
    csv<<','<<full<<','<<inner<<','<<outer<<','<<box<<','<<pixels<<','<<strip<<','<<grad
       <<','<<temporal<<','<<fade<<','<<changed<<','<<fixed<<'\n';
}
void test(Run& run,std::ostream& csv,const Clip& c,int n,const Input& in,int step) {
    std::vector<Bytes> previous(run.shaders.size());
    Bytes base,other;
    for(int start=0;start+n<=c.length;start+=step) {
        for(size_t id=0;id<run.shaders.size();id++) {
            auto& out=id?other:base;
            run.render(id,in,start,n,out);
            for(int j=1;j<n;j++) {
                size_t offset=(j-1)*in.stride();
                const uint8_t* prev=j>1 ? out.data()+offset-in.stride() :
                    previous[id].empty()?nullptr:previous[id].data();
                csv<<c.name<<','<<n<<','<<start<<','<<j<<','<<run.shaders[id].first;
                score(csv,c,start,n,j,in,out.data()+offset,base.data()+offset,prev,j>1?1:2);
            }
            if(step==n) previous[id].assign(out.end()-in.stride(),out.end());
        }
        csv.flush();
    }
}
void timePairs(Run& run,std::ostream& csv,const Input& in,int n) {
    Bytes out;
    for(size_t id=1;id<run.shaders.size();id++) {
        for(int i=-12;i<100;i++) {
            FxTiming t[2]{};
            int start=i<0?0:(i*7)%55;
            for(int k=0;k<2;k++) {
                int side=k^(i&1);
                t[side]=run.render(side?id:0,in,start,n,out,true);
            }
            if(i>=0 && t[0].flow_ms>=0 && t[1].flow_ms>=0)
                csv<<run.shaders[id].first<<','<<n<<','<<i<<','<<t[0].flow_ms<<','<<t[0].fusion_ms
                   <<','<<t[1].flow_ms<<','<<t[1].fusion_ms<<'\n';
        }
        csv.flush();
    }
}
// Read the actual FP16 confidences of the shipping shader. The two unused
// rows for axis zero are undefined and must be excluded.
void probe(Run& run,std::ostream& csv,const Clip& c,const Input& in) {
    auto& gpu=*run.gpu;
    gpu.resize(in.width,in.height,true);
    Texture data(gpu.device.Get(),2,9,LineFlow::format,0);
    for(int n:{2,4,6}) for(int start=0;start+n<=c.length;start+=n) {
        Run::expand(in.at(start),run.a,in.stride()/3);
        Run::expand(in.at(start+n),run.b,in.stride()/3);
        gpu.prepare(run.a.data(),run.b.data(),false,true);
        gpu.ctx->CopyResource(data.resource.Get(),gpu.lines->matches.resource.Get());
        Readback rd(gpu.ctx.Get(),data.resource.Get());
        float peak[2]{};
        for(int axis=0;axis<2;axis++) for(int band=0;band<=(axis?8:6);band++) {
            auto row=(const uint8_t*)rd.mapped.pData+rd.mapped.RowPitch*band;
            float v=DirectX::PackedVector::XMConvertHalfToFloat(((const uint16_t*)row)[axis*4+1]);
            peak[band!=0]=std::max(peak[band!=0],v);
        }
        csv<<c.name<<','<<n<<','<<start<<','<<peak[0]<<','<<peak[1]<<'\n';
    }
}

// Export unscaled RGB triplets for a local comparison. No captures in git.
void example(Run& run,std::ostream& csv,const fs::path& dir,const std::string& scene,
             const Input& in,int n,int frame,int x0,int y0,int x1,int y1) {
    int start=frame-frame%n;
    Bytes a,b;
    run.render(0,in,start,n,a);
    run.render(1,in,start,n,b);
    size_t i=(frame-start-1)*in.stride();
    auto file=scene+"-"+std::to_string(n)+"-"+std::to_string(frame)+".raw";
    std::ofstream f(dir/file,std::ios::binary);
    f.exceptions(std::ios::badbit|std::ios::failbit);
    const uint8_t* planes[]={a.data()+i,b.data()+i,in.at(frame)};
    for(auto src:planes) for(int y=y0;y<y1;y++)
        f.write((const char*)(src+3*(in.width*y+x0)),3*(x1-x0));
    csv<<scene<<','<<n<<','<<frame<<','<<file<<','<<x1-x0<<','<<y1-y0<<'\n';
}

#ifndef FX_RAIL_LOCAL
int main(int argc,char** argv) try {
    if(argc<7) throw std::runtime_error("bench mode adapter tier cacheRoot csv variant.cso ...");
    std::string mode=argv[1];
    Run run(std::stoi(argv[2]),std::stoi(argv[3]),argc,argv);
    fs::path root=argv[4];
    std::ofstream csv(argv[5]);
    csv.exceptions(std::ios::badbit|std::ios::failbit);
    auto dir=fs::path(argv[5]).parent_path();
    if(mode=="positive") {
        csv<<"scene,n,start,global,band\n";
        for(const auto& s:patterns) {
            Clip c{s.name,12,0,0,640,360};
            probe(run,csv,c,synth(s,12,0));
        }
        return 0;
    }
    if(mode=="probe") {
        csv<<"scene,n,start,global,band\n";
        for(const auto& c:clips) probe(run,csv,c,load(root/"rail-trigger092"/(c.name+".npy"),c.length));
        for(const auto& c:nine) probe(run,csv,c,load(dir/(c.name+".rgb"),c.length));
        return 0;
    }
    if(mode=="examples") {
        csv<<"scene,n,frame,file,width,height\n";
        for(const auto& s:patterns) {
            if(s.name=="overlay" || s.name=="reverse" || s.name=="partial")
                example(run,csv,dir,s.name+"1",synth(s,2,1),2,1,0,92,288,268);
        }
        for(const auto& c:nine) {
            auto in=load(root/(c.name+".rgb"),c.length);
            for(int j=0;j<3;j++) {
                auto [x,y,z,w,r]=c.marks[j];
                for(int n:{2,4,6})
                    example(run,csv,dir,c.name,in,n,31+30*j,std::max(0,4*x-12),
                            4*(std::min(y,w)-r)-12,std::min(1920,4*z+12),4*(std::max(y,w)+r)+12);
            }
        }
        return 0;
    }
    if(mode=="time") {
        csv<<"version,n,i,flow0,fusion0,flow1,fusion1\n"<<std::setprecision(10);
        auto in=load(root/"rail-trigger092/c191705.npy",60);
        for(int n:{2,4,6}) timePairs(run,csv,in,n);
        return 0;
    }
    csv<<"scene,n,start,j,version,full,edge16,edge80,box,pixels,strip,gradient,temporal,edgeTime,changed,fixed\n";
    if(mode=="synth" || mode=="stress") {
        for(const auto& s:patterns) for(int phase=0;phase<3;phase++) {
            if((mode=="synth")!=(phase==0)) continue;
            Clip clip{s.name+std::to_string(phase),0,0,s.partial?104:0,640,s.partial?232:360};
            for(int n:{2,4,6}) {
                clip.length=n;
                test(run,csv,clip,n,synth(s,n,phase),n);
            }
        }
    } else if(mode=="nine") {
        for(const auto& c:nine) {
            auto in=load(root/(c.name+".rgb"),c.length);
            for(int n:{2,4,6}) test(run,csv,c,n,in,n);
        }
    } else if(mode=="general") {
        for(auto& file:fs::directory_iterator(root/"geometry091/frames")) {
            if(file.path().extension()!=".npy") continue;
            int len=int((file.file_size()-128)/(1920*1080*3))-1;
            Clip clip{file.path().stem().string(),len,0,0,1920,1080};
            auto in=load(file.path(),len);
            for(int n:{2,4,6}) test(run,csv,clip,n,in,len);
        }
    } else if(mode=="dev" || mode=="hold") {
        for(const auto& c:clips) {
            if((mode=="hold")==(c.name==clips[0].name)) continue;
            auto in=load(root/"rail-trigger092"/(c.name+".npy"),c.length);
            for(int n:{2,4,6}) test(run,csv,c,n,in,n);
        }
    } else throw std::runtime_error("Unknown mode");
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
#endif
