// The shader exports its sampled positions. Only this CPU pass sees
// the synthetic layer masks, geometry, or reference frame.
struct Trace {
    struct Path {float ax,ay,bx,by;};
    Texture target,staging;
    std::ofstream output;
    std::vector<Path> paths;
    int w=0,h=0;
    void open(const fs::path& file){
        output.exceptions(std::ios::badbit|std::ios::failbit);
        output.open(file);
        output<<"scene,kind,start,n,j,style,speed,version,region,visible,sampled,shift,bar,pixels,better,worse,gain,loss,base,test\n";
    }
    void begin(FxContext& g,int width,int height){
        if(w!=width || h!=height){
            w=width;h=height;
            auto fmt=DXGI_FORMAT_R32G32B32A32_FLOAT;
            target=Texture(g.device.Get(),w,5*h,fmt,D3D11_BIND_UNORDERED_ACCESS);
            staging=Texture(g.device.Get(),w,5*h,fmt,0);
            paths.resize(5*w*h);
        }
        const float empty[]={-1,-1,-1,-1};
        g.ctx->ClearUnorderedAccessViewFloat(target.uav.Get(),empty);
        g.ctx->CSSetUnorderedAccessViews(7,1,target.uav.GetAddressOf(),nullptr);
    }
    void finish(FxContext& g){
        ID3D11UnorderedAccessView* empty=nullptr;
        g.ctx->CSSetUnorderedAccessViews(7,1,&empty,nullptr);
        g.ctx->CopyResource(staging.resource.Get(),target.resource.Get());
        Readback data(g.ctx.Get(),staging.resource.Get());
        for(int y=0;y<5*h;y++){
            auto row=static_cast<const uint8_t*>(data.mapped.pData)+size_t(y)*data.mapped.RowPitch;
            std::memcpy(paths.data()+y*w,row,w*sizeof(Path));
        }
    }
    // 0 = both endpoint footprints contain >=90% of this mask.
    // 1 = both contain >=50%, 2 = one or both are below 50%,
    // 3 = both <=10%. 4 = true point outside the image.
    int coverage(const Sample& c,int tag,const Path& p)const{
        auto support=[&](int frame,double x,double y){
            if(!(x>=0 && y>=0 && x<=w-1 && y<=h-1))return -1.;
            int i=int(x),j=int(y);
            double u=x-i,v=y-j;
            auto hit=[&](int dx,int dy){
                return (*c.mask)[frame*w*h+std::min(j+dy,h-1)*w+std::min(i+dx,w-1)]==tag;
            };
            return (1-v)*((1-u)*hit(0,0)+u*hit(1,0))+v*((1-u)*hit(0,1)+u*hit(1,1));
        };
        double a=support(c.start,p.ax,p.ay),b=support(c.start+c.n,p.bx,p.by);
        double least=std::min(a,b);
        if(least<0)return 4;
        if(least>=.90)return 0;
        if(least>=.50)return 1;
        return std::max(a,b)<=.10?3:2;
    }
    struct Total {Count count=0,better=0,worse=0,gain=0,loss=0,base=0,test=0;};
    void score(const Input& in,const Sample& c,const char* variant,int j,const Bytes& base,const Bytes& image){
        if(!c.mask)throw std::runtime_error("Synthetic input required");
        auto ref=in.at(c.start+j);
        auto a=base.data()+(j-1)*in.stride(),b=image.data()+(j-1)*in.stride();
        int slot=(12*j+c.n)/(2*c.n)-1;
        Total sums[2][5][4][5][3]{};
        const double spacing[]={7.5,13.,10.,17.};
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int q=y*w+x,tag=(*c.mask)[(c.start+j)*w*h+q];
            if(tag!=1 && tag!=2)continue;
            if(a[3*q]==b[3*q] && a[3*q+1]==b[3*q+1] && a[3*q+2]==b[3*q+2])continue;
            if(std::min({x,y,w-1-x,h-1-y})>=80)throw std::runtime_error("Interior edit");
            auto p=paths[slot*w*h+q];
            int sampled=coverage(c,tag,p);
            if(sampled==4)throw std::runtime_error("Changed pixel missing sampled positions");
            double dx=c.speed*(tag==1?1.:-.65);
            Path ideal{float(x-j*dx),float(y),float(x+(c.n-j)*dx),float(y)};
            int visible=coverage(c,tag,ideal);
            double error=std::max(std::hypot(p.ax-ideal.ax,p.ay-ideal.ay),
                                  std::hypot(p.bx-ideal.bx,p.by-ideal.by));
            // Pitch is measured in the coordinate normal to the
            // synthetic vertical bars before their periodic perturbation.
            double slope[]={.035,-.12,.22,-.04};
            auto pitchError=[&](double u,double v){
                return std::abs((1-.05*slope[c.style])*u+.05*v);
            };
            bool beyondPitch=tag==1 && std::max(pitchError(p.ax-ideal.ax,p.ay-ideal.ay),
                                         pitchError(p.bx-ideal.bx,p.by-ideal.by))>=.5*spacing[c.style];
            int shift=beyondPitch?4:error<=.5?0:error<=1?1:error<=2?2:3;
            // Recover the generator's nearest upright index. Exclude
            // crosspieces and their immediate filter footprints.
            auto barAt=[&](double u,double yy){
                double v=yy-211.-slope[c.style]*(u-400.);
                return std::abs(v)>46.?-999:int(std::round((u+.05*v)/spacing[c.style]));
            };
            int bar=0;
            if(tag==1 && sampled<2){
                int m=barAt(x-j*dx,y),aId=barAt(p.ax,p.ay),bId=barAt(p.bx-c.n*dx,p.by);
                if(m!=-999 && aId!=-999 && bId!=-999)bar=(m==aId && m==bId)?1:2;
            }
            int before=0,after=0;
            for(int k=3*q;k<3*q+3;k++){
                before+=std::abs(int(a[k])-ref[k]);
                after+=std::abs(int(b[k])-ref[k]);
            }
            auto& s=sums[tag-1][visible][sampled][shift][bar];
            ++s.count;s.base+=before;s.test+=after;
            s.better+=after<before;s.worse+=after>before;
            s.gain+=std::max(0,before-after);s.loss+=std::max(0,after-before);
        }
        for(int t=0;t<2;t++)for(int v=0;v<5;v++)for(int u=0;u<4;u++)for(int z=0;z<5;z++){
            for(int bar=0;bar<3;bar++){
                auto& s=sums[t][v][u][z][bar];
                if(s.count)output<<c.scene<<','<<c.kind<<','<<c.start<<','<<c.n<<','<<j<<','<<c.style<<','<<c.speed
                    <<','<<variant<<','<<(t?"post":"rim")<<','<<v<<','<<u<<','<<z<<','<<bar<<','<<s.count<<','<<s.better
                    <<','<<s.worse<<','<<s.gain<<','<<s.loss<<','<<s.base<<','<<s.test<<'\n';
            }
        }
    }
};
