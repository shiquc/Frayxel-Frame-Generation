// Appended to the private copy of the test harness after removing its main.
int main(int argc,char** argv) try {
    if(argc<8) throw std::runtime_error("active time adapter tier input_dir result.csv shaders...");
    Run run(std::stoi(argv[2]),std::stoi(argv[3]),argc,argv);
    auto video=load(fs::path(argv[4])/"c191705_654.rgb",120);
    auto in=layers(6,3,-1.85,&video);
    std::ofstream csv(argv[5]);
    csv.exceptions(std::ios::badbit|std::ios::failbit);
    csv<<"version,n,i,flow0,fusion0,flow1,fusion1\n"<<std::setprecision(10);
    Bytes out;
    for(size_t id=1;id<run.shaders.size();id++){
        for(int i=-12;i<100;i++){
            FxTiming times[2]{};
            for(int k=0;k<2;k++){
                int side=k^(i&1);
                times[side]=run.render(side?id:0,in,0,6,out,true);
            }
            if(i<0) continue;
            if(times[0].flow_ms<0 || times[1].flow_ms<0)throw std::runtime_error("Missing timestamp");
            csv<<run.shaders[id].first<<",6,"<<i<<","<<times[0].flow_ms<<","<<times[0].fusion_ms
               <<","<<times[1].flow_ms<<","<<times[1].fusion_ms<<"\n";
        }
    }
    return 0;
}catch(const std::exception& e){
    std::cerr<<e.what()<<"\n";
    return 1;
}
