// Private D3D11 probe. Reuse the original annotations, synthetic layers and SDK calls.
#define main legacyExtrasMain
#include "../rail_edges092/local/extras.cpp"
#undef main

namespace {
struct Vec { float x,y; };
struct Cell { Vec v[2]; };
using Grid=std::vector<Cell>;
#include "horizontal.h"
float distance(Vec a,Vec b) { return std::hypot(a.x-b.x,a.y-b.y); }
void require(bool ok,const char* reason) {
    if(!ok) throw std::runtime_error(reason);
}
Grid readGrid(FxContext& g,const Texture& src) {
    D3D11_TEXTURE2D_DESC desc{};
    src.resource->GetDesc(&desc);
    require(desc.Format==DXGI_FORMAT_R16G16B16A16_FLOAT,"Expected half4");
    Texture dst(g.device.Get(),desc.Width,desc.Height,desc.Format,0);
    g.ctx->CopyResource(dst.resource.Get(),src.resource.Get());
    Readback rb(g.ctx.Get(),dst.resource.Get());
    Grid cells(desc.Width*desc.Height);
    for(UINT y=0;y<desc.Height;y++){
        auto row=(const uint16_t*)((const uint8_t*)rb.mapped.pData+y*rb.mapped.RowPitch);
        for(UINT x=0;x<desc.Width;x++)for(int d=0;d<2;d++){
            using DirectX::PackedVector::XMConvertHalfToFloat;
            cells[y*desc.Width+x].v[d]={XMConvertHalfToFloat(row[4*x+2*d]),XMConvertHalfToFloat(row[4*x+2*d+1])};
        }
    }
    return cells;
}
struct Stats {
    int total=0,chosen=0,checked=0,available=0,missed=0,rejected=0,restored=0,swaps=0;
    double raw=0,best=0;
};
// This cost uses the true intermediate frame, never supplied to production code.
// 5x5 sparse RGB samples on a source patch, compared at a subpixel projection.
double patch(const Input& in,int src,int ref,int x,int y,Vec v,float phase){
    if(x<4 || y<4 || x>=in.width-4 || y>=in.height-4)return -1;
    float dx=phase*4*v.x,dy=phase*4*v.y;
    if(x+dx<4 || y+dy<4 || x+dx>=in.width-5 || y+dy>=in.height-5)return -1;
    int u=int(std::floor(dx)),w=int(std::floor(dy));
    float f=dx-u,g=dy-w;
    int stride=3*in.width;
    double sum=0;
    for(int j=-4;j<=4;j+=2)for(int i=-4;i<=4;i+=2){
        int p=(y+j)*stride+3*(x+i);
        auto a=in.at(src)+p,b=in.at(ref)+p+w*stride+3*u;
        for(int ch=0;ch<3;ch++){
            float r=(1-g)*((1-f)*b[ch]+f*b[ch+3])+g*((1-f)*b[ch+stride]+f*b[ch+stride+3]);
            sum+=std::abs(r-a[ch]);
        }
    }
    return sum/75;
}
struct Case {
    std::string scene;
    int n,start,j,style;
    double velocity;
    Mark mark;
    const Bytes* mask;
    bool onRail(int x,int y,int frame,int width,int height) const {
        if(mask)return mask->at((frame*height+y)*width+x)==1;
        const auto& m=mark;
        return x>=4*m.x && x<=4*m.z &&
            std::abs((y-4*m.y)*(m.z-m.x)-(m.w-m.y)*(x-4*m.x))<=4*m.r*(m.z-m.x);
    }
    void prefix(std::ostream& out) const {
        out<<scene<<','<<n<<','<<start<<','<<j<<','<<style<<','<<velocity;
    }
};
struct Lab {
    Run run;
    FxContext& g;
    Shader rank,pack,pair,off,offPair,inject,proposals,endpoints,guarded;
    fs::path out;
    std::ofstream scores,stats;
    bool search=false;
    Shader loadShader(const char* name){
        std::ifstream file(out/name,std::ios::binary);
        Bytes bytes((std::istreambuf_iterator<char>(file)),{});
        Shader shader;
        check(g.device->CreateComputeShader(bytes.data(),bytes.size(),nullptr,&shader),name);
        return shader;
    }
    Lab(int adapter,int tier,const fs::path& dir,const std::string& mode):
        run(adapter,tier,0,nullptr),g(*run.gpu),out(dir){
        rank=g.refinement->rank;
        g.loadShader(fxshader::Rgb,pack);
        g.loadShader(fxshader::RgbPair,pair);
        off=loadShader("edgeOff.cso");
        offPair=loadShader("edgeOffPair.cso");
        inject=loadShader("inject.cso");
        proposals=loadShader("props.cso");
        run.shaders.push_back({"off",loadShader("pass.cso")});
        run.shaders.push_back({"full",inject});
        auto consensus=run.consensus.front();
        run.consensus.resize(3,consensus);
        scores.exceptions(std::ios::badbit|std::ios::failbit);
        stats.exceptions(std::ios::badbit|std::ios::failbit);
        std::string suffix=mode+std::to_string(tier)+".csv";
        scores.open(out/("images-"+suffix));
        search=mode=="search";
        if(mode=="trial"){
            endpoints=loadShader("endpoints.cso");
            guarded=loadShader("guarded.cso");
        } else stats.open(out/("motion-"+suffix));
        scores<<"scene,n,start,j,style,speed,version,full,edge16,edge80,roi,rim,area,rimArea,changed,roiChanged,fixed,post,gradient,edgeGainBound\n";
        if(!endpoints)stats<<"scene,n,start,j,style,speed,region,total,chosen,checked,available,missed,rejected,restored,swaps,raw,best\n"<<std::setprecision(12);
    }
    // Replay an FP16 grid through the regular confidence and refinement stages.
    // Full-grid overrides replace only the already corrected final vectors.
    void render(const Input& in,const Case& c,Bytes& output,bool edge=true,int line=0,const Grid* grid=nullptr){
        g.packRgb=edge?pack:off;
        g.packRgbPair=edge?pair:offPair;
        g.refinement->rank=grid && line!=2?inject:rank;
        Texture tex;
        if(grid){
            int step=line==2?4:16;
            int width=(in.width+step-1)/step,height=(in.height+step-1)/step;
            require(grid->size()==size_t(width*height),"Bad replay geometry");
            tex=Texture(g.device.Get(),width,height,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D11_BIND_SHADER_RESOURCE);
            g.ctx->UpdateSubresource(tex.resource.Get(),0,nullptr,grid->data(),width*sizeof(Cell),0);
            g.ctx->CSSetShaderResources(6,1,tex.srv.GetAddressOf());
        }
        run.render(line,in,c.start,c.n,output);
        ID3D11ShaderResourceView* none=nullptr;
        g.ctx->CSSetShaderResources(6,1,&none);
    }
    struct Fields {
        Grid origin,selected,checked,nearest,exact,full;
        std::array<Grid,9> props;
    };
    Fields capture(){
        auto& r=*g.frames->grids;
        auto& l=g.frames->levels[2];
        // After the confidence pass, the swap leaves the input in r.checked.
        Fields f;
        f.origin=readGrid(g,r.checked);
        f.selected=readGrid(g,r.ranked);
        f.checked=readGrid(g,l.flow);
        f.full=readGrid(g,g.frames->levels.front().flow);
        f.nearest=f.exact=f.selected;
        UINT w=(l.width+3)/4,h=(l.height+3)/4;
        Texture temp(g.device.Get(),w,h,LineFlow::format,readWrite);
        g.ctx->CSSetConstantBuffers(0,1,g.constants.GetAddressOf());
        g.ctx->CSSetSamplers(0,1,g.sampler.GetAddressOf());
        for(UINT k=0;k<9;k++){
            g.run(proposals.Get(),{w,h,k,0,{}},(w+7)/8,(h+7)/8,
                  r.checked.srv.Get(),l.luma.srv.Get(),0,temp.uav.Get(),r.coarse.srv.Get());
            f.props[k]=readGrid(g,temp);
        }
        require(!memcmp(f.origin.data(),f.props[0].data(),f.origin.size()*sizeof(Cell)),"Wrong proposal source");
        return f;
    }
    void study(const Input& in,const Case& c,Fields& f,int step,const Matches* extra=nullptr){
        Stats zones[2];
        const int w=in.width,h=in.height;
        const bool full=step==4;
        const float scale=step/4.f;
        const int width=(w+step-1)/step;
        for(int gy=0;gy<(h+step-1)/step;gy++)for(int gx=0;gx<width;gx++){
            int i=gy*width+gx,x=std::min(w-1,gx*step+step/2),y=std::min(h-1,gy*step+step/2);
            if((full?f.full:f.origin)[i].v[0].x>=16384)continue;
            for(int d=0;d<2;d++){
                int src=c.start+(d?c.n:0);
                if(!c.onRail(x,y,src,w,h))continue;
                Vec chosen=(full?f.full:f.selected)[i].v[d];
                Vec checked=full?chosen:f.checked[i].v[d];
                Vec truth{float((d?-1:1)*c.n*c.velocity)/scale,0};
                // Synthetic rail labels must be visible at both endpoints.
                if(c.mask){
                    int tx=int(std::round(x+truth.x*scale));
                    if(tx<0||tx>=w||!c.onRail(tx,y,c.n-src,w,h))continue;
                }
                auto cost=[&](Vec v)->double{
                    if(c.mask)return distance(v,truth)*scale;
                    return patch(in,src,c.start+c.j,x,y,v,float(d?c.n-c.j:c.j)/c.n);
                };
                double first=cost(chosen);
                if(first<0)continue;
                auto& z=zones[std::min({x,y,w-1-x,h-1-y})<80];
                ++z.total;
                double best=first;
                Vec pick=chosen;
                if(!full){
                    float match=1e9f;
                    for(auto& grid:f.props){
                        Vec v=grid[i].v[d];
                        match=std::min(match,distance(chosen,v));
                        if(distance(v,f.origin[i].v[d])<.15f && &grid!=&f.props[0])continue;
                        double e=cost(v);
                        if(e>=0&&e<best){best=e;pick=v;}
                    }
                    require(match<.05f,"Rank winner outside nine proposals");
                    if(extra && (*extra)[i][d].peak>-2){
                        Vec v{(*extra)[i][d].dx*.25f,0};
                        double e=cost(v);
                        if(e>=0 && e<best){best=e;pick=v;}
                    }
                    f.nearest[i].v[d]=pick;
                    if(c.mask) f.exact[i].v[d]=truth;
                } else f.full[i].v[d]=truth;
                z.raw+=first;
                z.best+=best;
                z.swaps+=distance(chosen,pick)>.001f;
                if(c.mask){
                    bool good=first<=2,ok=cost(checked)<=2;
                    z.chosen+=good;
                    z.checked+=ok;
                    z.available+=best<=2;
                    z.missed+=!good&&best<=2;
                    z.rejected+=good&&!ok;
                    z.restored+=!good&&ok;
                }
            }
        }
        for(int rim=0;rim<2;rim++){
            const auto& z=zones[rim];
            c.prefix(stats);
            stats<<','<<(full?"fine":"rank")<<(rim?"Rim":"Inner")<<','<<z.total<<','<<z.chosen<<','<<z.checked
                 <<','<<z.available<<','<<z.missed<<','<<z.rejected<<','<<z.restored<<','<<z.swaps<<','<<z.raw<<','<<z.best<<'\n';
        }
    }
    void scoreFrame(const Input& in,const Case& c,const char* version,const Bytes& baseline,const Bytes& result){
        int w=in.width,h=in.height;
        int frame=c.start+c.j;
        auto ref=in.at(frame),a=baseline.data()+(c.j-1)*in.stride(),b=result.data()+(c.j-1)*in.stride();
        Count full=0,edge16=0,edge80=0,roi=0,rim=0,area=0,rimArea=0,changed=0,roiChanged=0,fixed=0,post=0,grad=0;
        std::vector<int> gain(((w+15)/16)*((h+15)/16));
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int p=y*w+x,idx=3*p,d=std::min({x,y,w-x-1,h-y-1});
            bool inside=c.onRail(x,y,frame,w,h);
            int err=0,diff=0,original=0;
            for(int k=idx;k<idx+3;k++){
                int v=int(b[k])-ref[k];
                err+=std::abs(v);
                diff|=b[k]^a[k];
                if(inside){
                    original+=std::abs(int(a[k])-ref[k]);
                    if(x) grad+=std::abs(v-(int(b[k-3])-ref[k-3]));
                    if(y) grad+=std::abs(v-(int(b[k-3*w])-ref[k-3*w]));
                }
            }
            full+=err;
            changed+=diff!=0;
            if(d<16)edge16+=err;
            if(d<80)edge80+=err;
            if(inside){
                roi+=err;area++;roiChanged+=diff!=0;
                if(d<80){
                    rim+=err;rimArea++;
                    gain[(y/16)*((w+15)/16)+x/16]+=original-err;
                }
            }
            if(c.mask){
                int tag=(*c.mask)[frame*w*h+p];
                if(tag==3)fixed+=err;
                if(tag==2)post+=err;
            }
        }
        Count bound=0;
        for(int diff:gain) bound+=std::max(0,diff);
        c.prefix(scores);
        scores<<','<<version<<','<<full<<','<<edge16<<','<<edge80<<','<<roi<<','<<rim<<','<<area<<','<<rimArea
            <<','<<changed<<','<<roiChanged<<','<<fixed<<','<<post<<','<<grad<<','<<bound<<'\n';
    }
    void evaluate(const Input& in,Case c){
        Bytes base,other;
        render(in,c,base);
        auto record=[&](const char* version,const Bytes& result){
            auto frame=c;
            do {
                scoreFrame(in,frame,version,base,result);
            } while(c.mask&&++frame.j<c.n);
        };
        record("base",base);
        if(endpoints){
            auto& io=*g.frames->transfers;
            ID3D11ShaderResourceView* inputs[]={io.a.srv.Get(),io.b.srv.Get()};
            ID3D11ShaderResourceView* empty[2]{};
            for(int i=0;i<2;i++){
                g.ctx->CSSetShaderResources(6,2,inputs);
                g.refinement->rank=i?guarded:endpoints;
                run.render(0,in,c.start,c.n,other);
                g.ctx->CSSetShaderResources(6,2,empty);
                record(i?"guarded":"endpoints",other);
            }
            return;
        }
        auto f=capture();
        if(search){
            auto candidates=horizontal(in.width,in.height,in.at(c.start),in.at(c.start+c.n));
            for(bool strict:{false,true}){
                auto replacement=replaceHorizontal(f.selected,candidates,(in.width+15)/16,strict);
                render(in,c,other,true,0,&replacement);
                record(strict?"supported":"horizontal",other);
            }
            study(in,c,f,16,&candidates);
            render(in,c,other,true,0,&f.nearest);
            record(c.mask?"nearest10":"patch10",other);
            return;
        }
        study(in,c,f,16);
        render(in,c,other,true,0,&f.selected);
        require(base==other,"Rank replay was not identical");
        if(c.mask){
            render(in,c,other,true,2,&f.full);
            require(base==other,"Final grid replay was not identical");
            study(in,c,f,4);
        }
        // Factorial design. Keep ranked fusion, smoothing and HUD enabled throughout.
        const char* versions[]={"base","noEdge","noLine","noEdgeLine","noRank","noEdgeRank","noLineRank","none"};
        for(int id=1;id<8;id++){
            render(in,c,other,!(id&1),(id&2)?1:0,(id&4)?&f.origin:nullptr);
            record(versions[id],other);
        }
        render(in,c,other,true,0,&f.nearest);
        record(c.mask?"nearest":"patch",other);
        if(c.mask){
            render(in,c,other,true,0,&f.exact);
            record("exactRank",other);
            render(in,c,other,true,2,&f.full);
            record("exactFine",other);
        }
    }
    void real(const Input& in,const Clip& clip){
        std::cerr<<clip.name<<"\n";
        for(int n:{2,4,6})for(int k=1;k<=3;k++){
            int frame=(clip.length*k/4)|1;
            evaluate(in,{clip.name,n,frame-frame%n,frame%n,-1,0,clip.marks[k-1],nullptr});
        }
        scores.flush(); stats.flush();
    }
    void synthetic(const std::string& name,const Input* bg,bool smoke){
        std::cerr<<name<<"\n";
        for(int s=0;s<4;s++)for(double v:{.85,-1.85,3.45,-7.35})for(int n:{2,4,6}){
            if(smoke && (s!=3||v!=-1.85))continue;
            Bytes mask;
            auto in=layers(n,s,v,bg,&mask);
            evaluate(in,{name,n,0,1,s,v,{},&mask});
        }
        scores.flush(); stats.flush();
    }
};
}
int main(int argc,char** argv) try {
    if(argc!=6)throw std::runtime_error("diagnostic adapter tier build dataDirectory mode");
    const fs::path root=argv[3],dir=argv[4];
    const std::string mode=argv[5];
    Lab lab(std::stoi(argv[1]),std::stoi(argv[2]),dir,mode);
    lab.synthetic("plain",nullptr,mode=="smoke");
    if(mode=="all" || mode=="trial" || mode=="search"){
        for(const auto& c:clips)lab.real(load(root/"rail-trigger092"/(c.name+".npy"),c.length),c);
        for(const auto& c:nine){
            auto in=load(dir/(c.name+".rgb"),c.length);
            lab.real(in,c);
            if(c.name=="c191705_654" || c.name=="s196949_670")
                lab.synthetic("overlay-"+c.name,&in,false);
        }
    }
    return 0;
} catch(const std::exception& ex){
    std::cerr<<ex.what()<<"\n";return 1;
}
