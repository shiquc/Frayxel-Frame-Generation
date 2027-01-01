#define FX_RAIL_LOCAL
#include "../bench.cpp"

// Recompute the coverage gate from the actual fp16 profile table, including
// rejected shifts. All maxima are upper bounds for the selected shift.
void evidence(Run& run,std::ostream& csv,const Clip& clip,const Input& in) {
    using DirectX::PackedVector::XMConvertHalfToFloat;
    auto& gpu=*run.gpu;
    gpu.resize(in.width,in.height,true);
    Texture texture(gpu.device.Get(),73,96,LineFlow::format,0);
    for(int n:{2,4,6}) for(int s=0;s+n<=clip.length;s+=n) {
        Run::expand(in.at(s),run.a,in.stride()/3);
        Run::expand(in.at(s+n),run.b,in.stride()/3);
        gpu.prepare(run.a.data(),run.b.data(),false,true);
        gpu.ctx->CopyResource(texture.resource.Get(),gpu.lines->evidence.resource.Get());
        Readback rd(gpu.ctx.Get(),texture.resource.Get());
        float global=0,band=0,peak=0,raw=0;
        int support=0;
        for(int axis=0;axis<2;axis++) {
            float z[9][73]{};
            int counts[9][73]{};
            for(int tile=0;tile<48;tile++) {
                auto p=(const uint16_t*)((const uint8_t*)rd.mapped.pData+(48*axis+tile)*rd.mapped.RowPitch);
                float per=0;
                for(int d=40;d<73;d++) per=std::max(per,XMConvertHalfToFloat(p[d*4+2]));
                float t=std::clamp((per-.29f)/.28f,0.f,1.f);
                float period=t*t*(3-2*t);
                int b=1+(axis?tile%8:tile/8);
                for(int d=0;d<73;d++) {
                    float strength=XMConvertHalfToFloat(p[d*4+1]);
                    float w=period*strength;
                    raw=std::max(raw,strength);
                    peak=std::max(peak,w);
                    z[0][d]+=w;
                    z[b][d]+=w;
                    counts[b][d]+=w>.4f;
                }
            }
            for(int d=0;d<73;d++) {
                global=std::max(global,z[0][d]/48);
                for(int b=1;b<9;b++) {
                    band=std::max(band,z[b][d]/(axis?6:8));
                    support=std::max(support,counts[b][d]);
                }
            }
        }
        csv<<clip.name<<','<<n<<','<<s<<','<<global<<','<<band<<','<<raw<<','<<peak<<','<<support<<'\n';
    }
    csv.flush();
}

void spot(Run& run,std::ostream& csv,const Clip& clip,const Input& in) {
    Bytes base,tested;
    for(int n:{2,4,6}) for(int k=1;k<=3;k++) {
        int frame=(clip.length*k/4)|1,start=frame-frame%n,j=frame-start;
        for(size_t id=0;id<run.shaders.size();id++) {
            auto& out=id?tested:base;
            run.render(id,in,start,n,out);
            size_t index=(j-1)*in.stride();
            csv<<clip.name<<','<<n<<','<<start<<','<<j<<','<<run.shaders[id].first;
            score(csv,clip,start,n,j,in,out.data()+index,base.data()+index,nullptr,0);
        }
    }
    csv.flush();
}

int main(int argc,char** argv) try {
    if(argc<7) throw std::runtime_error("local mode adapter tier cacheRoot csv variant.cso ...");
    std::string mode=argv[1];
    Run run(std::stoi(argv[2]),std::stoi(argv[3]),argc,argv);
    fs::path root=argv[4],dir=fs::path(argv[5]).parent_path();
    std::ofstream csv(argv[5]);
    csv.exceptions(std::ios::badbit|std::ios::failbit);
    if(mode=="evidence") csv<<"scene,n,start,global,band,raw,tile,strongTiles\n";
    else csv<<"scene,n,start,j,version,full,edge16,edge80,box,pixels,strip,gradient,temporal,edgeTime,changed,fixed\n";
    if(mode!="evidence" && mode!="spot" && mode!="tune" && mode!="valid")
        throw std::runtime_error("Unknown mode");
    auto process=[&](const Clip& c,const fs::path& path,bool tune) {
        if((mode=="spot" || mode=="tune") && !tune) return;
        if(mode=="valid" && tune) return;
        Input in=load(path,c.length);
        if(mode=="evidence") evidence(run,csv,c,in);
        else if(mode=="spot") spot(run,csv,c,in);
        else for(int n:{2,4,6}) test(run,csv,c,n,in,n);
    };
    for(const auto& c:clips) process(c,root/"rail-trigger092"/(c.name+".npy"),&c==clips);
    for(const auto& c:nine) process(c,dir/(c.name+".rgb"),&c==nine || &c==nine+2);
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
