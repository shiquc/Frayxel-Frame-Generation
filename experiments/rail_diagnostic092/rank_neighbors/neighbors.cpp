// A/B on the ranked stage only. Keep the shipping search, confidence,
// synthesis and line passes, including compact luma in tier 2.
#define FX_RAIL_LOCAL
#include "../../rail_edges092/bench.cpp"

int main(int argc,char** argv)try{
    if(argc!=5)throw std::runtime_error("neighbors adapter tier windows output");
    const fs::path dir=argv[4];
    Run run(std::stoi(argv[1]),std::stoi(argv[2]),0,nullptr);
    auto& g=*run.gpu;
    Shader rank[3]={g.refinement->rank};
    for(int i=1;i<=2;i++){
        std::ifstream file(dir/(i==1?"13.cso":"9.cso"),std::ios::binary);
        Bytes data((std::istreambuf_iterator<char>(file)),{});
        check(g.device->CreateComputeShader(data.data(),data.size(),nullptr,&rank[i]),"Rank test");
    }
    std::vector<fs::path> samples;
    for(auto& e:fs::directory_iterator(argv[3]))if(e.path().extension()==".npy")samples.push_back(e.path());
    std::sort(samples.begin(),samples.end());
    if(samples.size()!=72)throw std::runtime_error("Expected 72 windows");
    std::ofstream csv;
    csv.exceptions(std::ios::badbit|std::ios::failbit);
    csv.open(dir/(std::string("rank")+argv[2]+".csv"));
    csv<<"window,n,j,start,first,rgb9,rgb13,grad9,grad13,changed,flow9,flow13,pack9,pack13\n"<<std::setprecision(10);
    Bytes image[3];
    for(size_t i=0;i<samples.size();i++){
        auto& file=samples[i];
        int length=fs::file_size(file)==43545728?6:12;
        auto in=load(file,length);
        for(int n:{2,4,6}){
            int start=(length-n)/2;
            auto render=[&](int v,bool timed){
                g.refinement->rank=rank[v];
                return run.render(0,in,start,n,image[v],timed);
            };
            if(i==0)for(int k=0;k<8;k++)render(k%2,true);
            FxTiming timing[2]{};
            for(int k=0;k<2;k++){
                int v=k^int(i&1);
                timing[v]=render(v,true);
            }
            render(2,false);
            if(image[0]!=image[2])throw std::runtime_error("Recompiled control mismatch "+file.string());
            for(int j=1;j<n;j++){
                const uint8_t *ref=in.at(start+j),*a=image[0].data()+(j-1)*in.stride(),*b=image[1].data()+(j-1)*in.stride();
                Count e0=0,e1=0,g0=0,g1=0,changed=0;
                int w=in.width,h=in.height;
                #pragma omp parallel for num_threads(4) reduction(+:e0,e1,g0,g1,changed)
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    int q=(y*w+x)*3;
                    changed+=a[q]!=b[q] || a[q+1]!=b[q+1] || a[q+2]!=b[q+2];
                    for(int p=q;p<q+3;p++){
                        int u=int(a[p])-ref[p],v=int(b[p])-ref[p];
                        e0+=std::abs(u);e1+=std::abs(v);
                        if(x){
                            g0+=std::abs(u-a[p-3]+ref[p-3]);
                            g1+=std::abs(v-b[p-3]+ref[p-3]);
                        }
                        if(y){
                            g0+=std::abs(u-a[p-3*w]+ref[p-3*w]);
                            g1+=std::abs(v-b[p-3*w]+ref[p-3*w]);
                        }
                    }
                }
                csv<<file.stem().string()<<','<<n<<','<<j<<','<<start<<','<<(i&1)<<','<<e0<<','<<e1<<','
                   <<g0<<','<<g1<<','<<changed<<','<<timing[0].flow_ms<<','<<timing[1].flow_ms<<','
                   <<timing[0].fusion_ms<<','<<timing[1].fusion_ms<<'\n';
            }
        }
        csv.flush();
    }
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
