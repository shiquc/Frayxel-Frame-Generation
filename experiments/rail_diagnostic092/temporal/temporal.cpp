// Standalone D3D11 probe. Reuse the existing endpoint, mask and mark definitions.
#define FX_RAIL_LOCAL
#include "../../rail_edges092/bench.cpp"
#include "crossed.h"
namespace {
const char* names[]={"base","control","present","history","cycle","local"};
struct Sample {
    std::string scene,kind;
    int start,n,j,style;
    double speed;
    Mark mark;
    const Bytes* mask;
};
#ifdef FX_TRACK_ENDPOINTS
#include "ownership/trace.h"
#endif
struct Lab {
#ifdef FX_TRACK_ENDPOINTS
    Trace trace;
#endif
    Run run;
    FxContext& g;
    fs::path out;
    Shader rgb[6],pair[6];
    Texture prior;
    int width=0,height=0;
    std::ofstream csv;
    Bytes base,other;
    Shader read(const std::string& name){
        std::ifstream stream(out/name,std::ios::binary);
        Bytes bytes((std::istreambuf_iterator<char>(stream)),{});
        Shader s;
        check(g.device->CreateComputeShader(bytes.data(),bytes.size(),nullptr,&s),name.c_str());
        return s;
    }
    Lab(int adapter,int tier,const fs::path& dir,const std::string& mode):
        run(adapter,tier,0,nullptr),g(*run.gpu),out(dir){
        g.loadShader(fxshader::Rgb,rgb[0]);g.loadShader(fxshader::RgbPair,pair[0]);
        for(int i=1;i<6;i++){
            rgb[i]=read(std::to_string(i-1)+".cso");
            pair[i]=read(std::to_string(i-1)+".pair");
        }
        csv.exceptions(std::ios::badbit|std::ios::failbit);
        csv.open(out/(mode+std::to_string(tier)+".csv"));
#ifdef FX_TRACK_ENDPOINTS
        trace.open(out/("trace-"+mode+std::to_string(tier)+".csv"));
#endif
        if(mode=="time")csv<<"version,n,i,flow0,flow1,fusion0,fusion1\n"<<std::setprecision(10);
        else csv<<"scene,kind,start,n,j,style,speed,version,full,edge80,roi,rim,area,rimArea,gradient,post,fixed,background,changed,rimChanged,innerChanged,edgeTime,rimTime,maxChange\n";
    }
    void preparePrior(const Input& in,const Sample& c){
        if(width!=in.width || height!=in.height){
            width=in.width;height=in.height;
            g.resize(width,height,true);
            prior=Texture(g.device.Get(),(width+3)/4,(height+3)/4,LineFlow::format,readWrite);
        }
        if(c.kind=="reset"){
            const float sentinel[]={16384,16384,16384,16384};
            g.ctx->ClearUnorderedAccessViewFloat(prior.uav.Get(),sentinel);
            return;
        }
        int p=c.start-c.n;
        if(c.kind=="reverse")p=c.start+c.n;
        if(c.kind=="paused")p=c.start;
        if(p<0)throw std::runtime_error("missing prior frame");
        Run::expand(in.at(p),run.a,in.stride()/3);
        Run::expand(in.at(c.start),run.b,in.stride()/3);
        g.prepare(run.a.data(),run.b.data(),false,true);
        g.unbindImages();
        std::swap(prior,g.frames->levels.front().flow);
    }
    void choose(int id){
        g.packRgb=rgb[id];g.packRgbPair=pair[id];
        ID3D11ShaderResourceView* old=id>=3?prior.srv.Get():nullptr;
        g.ctx->CSSetShaderResources(6,1,&old);
    }
    // Recompose with the identical current grid using the SDK's packed RGB path.
    void replay(int n){
        auto& io=*g.frames->transfers;
        ID3D11ShaderResourceView* frames[]={io.a.srv.Get(),io.b.srv.Get()};
        g.bindPair(frames);
        ID3D11UnorderedAccessView* outputs[FX_MAX_OUTPUTS]{};
        for(int j=0;j<n-1;j++)outputs[j]=io.outputs[j].image.uav.Get();
        g.fuse(fusionSettings(width,height,nullptr),n,outputs,true);
        for(int j=0;j<n-1;j++){
            auto& target=io.outputs[j];
            g.ctx->CopyResource(target.staging.resource.Get(),target.image.resource.Get());
        }
        other.resize(base.size());
        for(int j=0;j<n-1;j++){
            Readback data(g.ctx.Get(),io.outputs[j].staging.resource.Get());
            copyFrame(data.mapped,other.data()+size_t(j)*width*height*3,height,width*3);
        }
    }
    void score(const Input& in,const Sample& c,int id,const Bytes& image,int phase){
        int frame=c.start+phase,w=in.width,h=in.height;
        const uint8_t *ref=in.at(frame),*b=image.data()+(phase-1)*in.stride(),*a=base.data()+(phase-1)*in.stride();
        auto m=c.mark;
        Count full=0,edge=0,roi=0,rim=0,area=0,ra=0,gradient=0,post=0,fixed=0,bg=0;
        Count changed=0,rc=0,inner=0,time=0,timeRim=0;
        std::vector<int> rowMax(h);
        #pragma omp parallel for num_threads(4) reduction(+:full,edge,roi,rim,area,ra,gradient,post,fixed,bg,changed,rc,inner,time,timeRim)
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int q=y*w+x,d=std::min({x,y,w-x-1,h-y-1});
            bool marked=m.r && x>=4*m.x && x<=4*m.z &&
                std::abs((y-4*m.y)*(m.z-m.x)-(m.w-m.y)*(x-4*m.x))<=4*m.r*(m.z-m.x);
            int tag=c.mask?(*c.mask)[frame*w*h+q]:int(marked);
            int e=0,delta=0,dt=0;
            for(int k=3*q;k<3*q+3;k++){
                int r=int(b[k])-ref[k];
                e+=std::abs(r);
                delta=std::max(delta,std::abs(int(a[k])-b[k]));
                if(tag==1){
                    if(x)gradient+=std::abs(r-(int(b[k-3])-ref[k-3]));
                    if(y)gradient+=std::abs(r-(int(b[k-3*w])-ref[k-3*w]));
                }
                if(d<80){
                    int prev=k-3*w*h;
                    int prevError=phase==1?0:int(b[prev])-ref[prev];
                    dt+=std::abs(r-prevError);
                    if(phase==c.n-1)dt+=std::abs(r);
                }
            }
            full+=e;
            if(d<80){edge+=e;time+=dt;}
            if(tag==1){
                roi+=e;area++;
                if(d<80){rim+=e;ra++;timeRim+=dt;rc+=delta!=0;}
            }else if(tag==2)post+=e;
            else if(tag==3)fixed+=e;
            else bg+=e;
            changed+=delta!=0;
            inner+=delta!=0 && d>=80;
            rowMax[y]=std::max(rowMax[y],delta);
        }
        csv<<c.scene<<','<<c.kind<<','<<c.start<<','<<c.n<<','<<phase<<','<<c.style<<','<<c.speed
           <<','<<names[id]<<','<<full<<','<<edge<<','<<roi<<','<<rim<<','<<area<<','<<ra<<','<<gradient
           <<','<<post<<','<<fixed<<','<<bg<<','<<changed<<','<<rc<<','<<inner<<','<<time<<','<<timeRim
           <<','<<*std::max_element(rowMax.begin(),rowMax.end())<<'\n';
    }
    void batch(const Input& in,const Sample& c){
        preparePrior(in,c);
        choose(0);run.render(0,in,c.start,c.n,base);
        for(int id=0;id<6;id++){
            choose(id);
#ifdef FX_TRACK_ENDPOINTS
            if(id==3)trace.begin(g,width,height);
#endif
            if(id)replay(c.n);
#ifdef FX_TRACK_ENDPOINTS
            if(id==3)trace.finish(g);
            if(id>=3)for(int j=1;j<c.n;j++)trace.score(in,c,names[id],j,base,other);
#endif
            if((id==1 || (id>=3 && c.kind=="reset")) && base!=other)
                throw std::runtime_error("Control mismatch "+c.scene+" "+names[id]);
            for(int j=1;j<c.n;j++)if(!c.j || j==c.j)score(in,c,id,id?other:base,j);
        }
        choose(0);
    }
    void marked(const Input& in,const Clip& clip){
        std::cerr<<clip.name<<"\n";
        for(int n:{2,4,6})for(int k=1;k<=3;k++){
            int frame=(clip.length*k/4)|1;
            batch(in,{clip.name,"marked",frame-frame%n,n,frame%n,-1,0,clip.marks[k-1],nullptr});
        }
        csv.flush();
    }
    void sequence(const Input& in,const Clip& clip){
        std::cerr<<clip.name<<" sequence\n";
        for(int n:{4,6})for(int start=24;start<72;start+=n){
            batch(in,{clip.name,"sequence",start,n,0,-1,0,{},nullptr});
        }
        csv.flush();
    }
    void stress(const Input* bg,const std::string& name,bool smoke){
        std::cerr<<name<<" stress\n";
        for(int style:{0,3})for(double speed:{-1.85,3.45,-7.35})for(int n:{2,4,6}){
            if(smoke && (style!=3||speed!=-1.85))continue;
            Bytes mask;
            auto in=crossed(2*n,style,speed,bg,&mask);
            for(std::string kind:{"coast","reverse","paused","reset"})
                batch(in,{name,kind,n,n,0,style,speed,{},&mask});
        }
        csv.flush();
    }
    void offset(const Input* bg,const std::string& name){
        // Change only P. Keep the video backdrop at its original time,
        // even when the superimposed post and fence change direction.
        for(int style:{1,2})for(double speed:{1.35,-5.15})for(int n:{2,4,6}){
            Bytes mask;
            auto in=crossed(2*n,style,speed,bg,&mask);
            batch(in,{name,"coast",n,n,0,style,speed,{},&mask});
            for(double factor:{-.65,1.65}){
                auto prev=crossed(2*n,style,factor*speed,bg);
                std::copy_n(prev.at(0),in.stride(),in.pixels.begin());
                batch(in,{name,factor<0?"partial":"slower",n,n,0,style,speed,{},&mask});
            }
        }
        csv.flush();
    }
    void general(const fs::path& dir){
        std::vector<fs::path> paths;
        for(auto& e:fs::directory_iterator(dir))
            if(e.path().extension()==".npy")paths.push_back(e.path());
        std::sort(paths.begin(),paths.end());
        for(auto& path:paths){
            auto bytes=fs::file_size(path);
            int length=bytes==43545728?6:12;
            if(bytes!=128+size_t(length+1)*1920*1080*3)throw std::runtime_error(path.string());
            auto in=load(path,length);
            for(int n:{2,4,6})if(length>=2*n)
                batch(in,{path.stem().string(),"general",n,n,0,-1,0,{},nullptr});
        }
    }
    void timing(const Input& in){
        for(int n:{2,4,6})for(int id:{2,3,4,5}){
            for(int i=-8;i<60;i++){
                int start=6+(i<0?0:(i*7)%48);
                preparePrior(in,{"time","time",start,n,0,-1,0,{},nullptr});
                FxTiming t[2]{};
                for(int p=0;p<2;p++){
                    int side=p^(i&1);
                    choose(side?id:0);
                    t[side]=run.render(0,in,start,n,other,true);
                }
                choose(0);
                if(i>=0) csv<<names[id]<<','<<n<<','<<i<<','<<t[0].flow_ms<<','<<t[1].flow_ms
                         <<','<<t[0].fusion_ms<<','<<t[1].fusion_ms<<'\n';
            }
            csv.flush();
        }
    }
};
}
int main(int argc,char** argv)try{
    if(argc!=6)throw std::runtime_error("temporal adapter tier root output mode");
    fs::path root=argv[3],dir=argv[4];
    std::string mode=argv[5];
    int invalidation=0;
    if(!(std::ifstream(dir/"invalidation.txt")>>invalidation))throw std::runtime_error("Missing shader set");
    if(invalidation==1){names[4]="turn";names[5]="layer";}
    if(invalidation==2){names[4]="support";names[5]="ridge";}
    if(invalidation==3){names[4]="nearby";names[5]="paired";}
    if(invalidation==4){names[4]="cross";names[5]="corroborate";}
    Lab lab(std::stoi(argv[1]),std::stoi(argv[2]),dir,mode);
    if(mode=="time")lab.timing(load(root/"rail-trigger092/c191705.npy",60));
    else if(mode=="smoke" || mode=="stress"){
        lab.stress(nullptr,"plain",mode=="smoke");
        if(mode=="stress")for(std::string name:{"c191705_654","s196949_670"}){
            auto video=load(dir/(name+".rgb"),120);
            lab.stress(&video,name,false);
        }
    }else if(mode=="offset"){
        lab.offset(nullptr,"plain");
        for(std::string name:{"c374417_870","s207921_1160"}){
            auto video=load(dir/(name+".rgb"),120);
            lab.offset(&video,name);
        }
    }else if(mode=="general")lab.general(root/"geometry091/frames");
    else if(mode=="marked"){
        for(const auto& c:clips)lab.marked(load(root/"rail-trigger092"/(c.name+".npy"),c.length),c);
        for(const auto& c:nine)lab.marked(load(dir/(c.name+".rgb"),c.length),c);
    }else if(mode=="sequence"){
        for(const auto& c:clips)if(c.length>=72)lab.sequence(load(root/"rail-trigger092"/(c.name+".npy"),c.length),c);
        for(const auto& c:nine)
            if(c.name=="c191705_654"||c.name=="s196949_670"||c.name=="s207921_1160"||c.name=="f126878_532")
                lab.sequence(load(dir/(c.name+".rgb"),c.length),c);
    }else throw std::runtime_error("unknown mode");
    return 0;
}catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
