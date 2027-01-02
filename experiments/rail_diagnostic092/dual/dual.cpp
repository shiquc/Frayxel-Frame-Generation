// Compile only in the standalone D3D11 lab. Reuse the original masks and marks.
#define main unusedExtrasMain
#include "../../rail_edges092/local/extras.cpp"
#undef main
#include "shifted.h"
namespace {
const char* labels[]={"base","control","blend","visible","limited"};
struct Batch {
    std::string name;
    int n,start,j,style;
    double speed;
    Mark m;
    const Bytes* mask;
};
struct Lab {
    Run run;
    FxContext& g;
    fs::path out;
    Shader profile,rgb[5],pair[5];
    std::ofstream csv;
    Shader shader(const std::string& name){
        std::ifstream f(out/name,std::ios::binary);
        Bytes blob((std::istreambuf_iterator<char>(f)),{});
        Shader s;
        check(g.device->CreateComputeShader(blob.data(),blob.size(),nullptr,&s),name.c_str());
        return s;
    }
    Lab(int adapter,int tier,const fs::path& dir,const std::string& mode):
        run(adapter,tier,0,nullptr),g(*run.gpu),out(dir){
#ifdef TWO_PATHS
        labels[2]="color"; labels[3]="context"; labels[4]="support";
#else
        profile=shader("profiles.cso");
#endif
        g.loadShader(fxshader::Rgb,rgb[0]);
        g.loadShader(fxshader::RgbPair,pair[0]);
        for(int i=1;i<=4;i++){
            rgb[i]=shader(std::to_string(i-1)+".rgb");
            pair[i]=shader(std::to_string(i-1)+".pair");
        }
        csv.exceptions(std::ios::badbit|std::ios::failbit);
        csv.open(out/(mode+std::to_string(tier)+".csv"));
        if(mode=="time")
            csv<<"version,n,i,flow0,flow1,fusion0,fusion1\n"<<std::setprecision(10);
        else
            csv<<"scene,n,start,j,style,speed,version,full,edge16,edge80,roi,rim,area,rimArea,changed,roiChanged,fixed,post,background,gradient,timeRim,innerChanged,maxChange\n";
    }
    FxTiming render(int id,const Input& input,int start,int n,Bytes& result,bool timed=false){
        g.dualPass=id?profile:Shader{};
        g.packRgb=rgb[id]; g.packRgbPair=pair[id];
        auto timing=run.render(0,input,start,n,result,timed);
        ID3D11ShaderResourceView* none=nullptr;
        g.ctx->CSSetShaderResources(6,1,&none);
        return timing;
    }
    void score(const Input& in,const Batch& c,int j,int id,const Bytes& base,const Bytes& test){
        int w=in.width,h=in.height,frame=c.start+j;
        auto a=base.data()+(j-1)*in.stride(),b=test.data()+(j-1)*in.stride(),ref=in.at(frame);
        Mark m=c.m;
        Count full=0,edge16=0,edge80=0,roi=0,rim=0,area=0,rimArea=0,changed=0,selected=0;
        Count post=0,fixed=0,background=0,grad=0,temporal=0,inner=0;
        std::vector<int> rowMax(h);
        #pragma omp parallel for num_threads(4) reduction(+:full,edge16,edge80,roi,rim,area,rimArea,changed,selected,post,fixed,background,grad,temporal,inner)
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int p=y*w+x,d=std::min({x,y,w-x-1,h-y-1});
            bool strip=m.r && x>=4*m.x && x<=4*m.z &&
                std::abs((y-4*m.y)*(m.z-m.x)-(m.w-m.y)*(x-4*m.x))<=4*m.r*(m.z-m.x);
            int tag=c.mask?(*c.mask)[frame*w*h+p]:int(strip);
            int e=0,delta=0;
            for(int k=3*p;k<3*p+3;k++){
                int r=int(b[k])-ref[k];
                e+=std::abs(r);
                delta=std::max(delta,std::abs(int(b[k])-a[k]));
                if(tag==1){
                    if(x)grad+=std::abs(r-(int(b[k-3])-ref[k-3]));
                    if(y)grad+=std::abs(r-(int(b[k-3*w])-ref[k-3*w]));
                    if(c.mask && d<80 && j>1){
                        int prev=k-3*w*h;
                        temporal+=std::abs(r-(int(b[prev])-ref[prev]));
                    }
                }
            }
            full+=e;
            if(d<16)edge16+=e;
            if(d<80)edge80+=e;
            if(tag==1){
                roi+=e; area++;
                if(d<80){rim+=e;rimArea++;}
                selected+=delta!=0;
            } else if(tag==2)post+=e;
            else if(tag==3)fixed+=e;
            else background+=e;
            changed+=delta!=0;
            inner+=(d>=80 && delta!=0);
            rowMax[y]=std::max(rowMax[y],delta);
        }
        csv<<c.name<<','<<c.n<<','<<c.start<<','<<j<<','<<c.style<<','<<c.speed<<','<<labels[id]
           <<','<<full<<','<<edge16<<','<<edge80<<','<<roi<<','<<rim<<','<<area<<','<<rimArea
           <<','<<changed<<','<<selected<<','<<fixed<<','<<post<<','<<background<<','<<grad
           <<','<<temporal<<','<<inner<<','<<*std::max_element(rowMax.begin(),rowMax.end())<<'\n';
    }
    void batch(const Input& input,const Batch& c){
        Bytes base,test;
        for(int id=0;id<=4;id++){
            auto& result=id?test:base;
            render(id,input,c.start,c.n,result);
            if(id==1 && base!=result)throw std::runtime_error("Control failed: "+c.name);
            for(int j=1;j<c.n;j++)if(c.j==0 || j==c.j)score(input,c,j,id,base,result);
        }
    }
    void synth(const std::string& name,const Input* bg,bool smoke){
        std::cerr<<name<<"\n";
        for(int style=0;style<4;style++)for(double speed:{.85,-1.85,3.45,-7.35})for(int n:{2,4,6}){
            if(smoke && (speed!=-1.85 || (style!=0 && style!=3))) continue;
            Bytes mask;
            auto in=layers(n,style,speed,bg,&mask);
            batch(in,{name,n,0,0,style,speed,{},&mask});
        }
        csv.flush();
    }
    void real(const Input& in,const Clip& c){
        std::cerr<<c.name<<"\n";
        for(int n:{2,4,6})for(int k=1;k<=3;k++){
            int frame=(c.length*k/4)|1;
            batch(in,{c.name,n,frame-frame%n,frame%n,-1,0,c.marks[k-1],nullptr});
        }
        csv.flush();
    }
    void cross(const Input& bg,const std::string& name){
        for(bool right:{false,true})for(int style:{0,3})for(double speed:{-1.85,3.45,-7.35})for(int n:{2,4,6}){
            Bytes mask;
            auto in=shifted(n,style,speed,right,&bg,&mask);
            batch(in,{(right?"right-":"left-")+name,n,0,0,style,speed,{},&mask});
        }
        csv.flush();
    }
    void timing(const Input& in){
        Bytes outPixels;
        for(int n:{2,4,6})for(int id:{2,3,4}){
            for(int i=-8;i<60;i++){
                FxTiming timing[2]{};
                for(int p=0;p<2;p++){
                    int side=p^(i&1);
                    timing[side]=render(side?id:0,in,i<0?0:(i*7)%55,n,outPixels,true);
                }
                if(i>=0) csv<<labels[id]<<','<<n<<','<<i<<','<<timing[0].flow_ms<<','<<timing[1].flow_ms
                         <<','<<timing[0].fusion_ms<<','<<timing[1].fusion_ms<<'\n';
            }
            csv.flush();
        }
    }
};
}
int main(int argc,char** argv)try{
    if(argc!=7)throw std::runtime_error("dual adapter tier root output mode cache");
    fs::path root=argv[3],dir=argv[4],cache=argv[6];
    std::string mode=argv[5];
    Lab lab(std::stoi(argv[1]),std::stoi(argv[2]),dir,mode);
    if(mode=="time")lab.timing(load(root/"rail-trigger092/c191705.npy",60));
    else if(mode=="cross"){
        for(std::string name:{"s196949_670","c191705_654","s207921_1160"})
            lab.cross(load(cache/(name+".rgb"),120),name);
    }
    else if(mode=="general"){
        for(auto& file:fs::directory_iterator(root/"geometry091/frames")){
            if(file.path().extension()!=".npy")continue;
            int len=int((file.file_size()-128)/(1920*1080*3))-1;
            auto in=load(file.path(),len);
            for(int n:{2,4,6})lab.batch(in,{file.path().stem().string(),n,0,0,-2,0,{},nullptr});
        }
    }else{
        lab.synth("plain",nullptr,mode=="smoke");
        if(mode=="all"){
            for(const auto& c:clips)lab.real(load(root/"rail-trigger092"/(c.name+".npy"),c.length),c);
            for(const auto& c:nine){
                auto in=load(cache/(c.name+".rgb"),c.length);
                lab.real(in,c);
                if(c.name=="s196949_670"||c.name=="c191705_654"||c.name=="c374417_870"||c.name=="s207921_1160")
                    lab.synth("overlay-"+c.name,&in,false);
            }
        }
    }
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
