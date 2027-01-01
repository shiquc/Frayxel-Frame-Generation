// Called after the baseline pair has been warmed, before first use of each variant.
using Pair=std::pair<Shader,Shader>;
std::vector<Pair> fusion;
void loadFusion(const fs::path& file) {
    Pair p;
    auto read=[&](const char* ext,Shader& s) {
        auto name=fs::path(file).replace_extension(ext);
        if(!fs::exists(name))return;
        std::ifstream f(name,std::ios::binary);
        Bytes blob((std::istreambuf_iterator<char>(f)),{});
        check(gpu->device->CreateComputeShader(blob.data(),blob.size(),nullptr,&s),"Private packRgb");
    };
    read(".packed",p.first);
    read(".pair",p.second);
    if(bool(p.first)!=bool(p.second))throw std::runtime_error("Incomplete RGB shader pair");
    fusion.push_back(p);
}
void bindFusion(size_t i) {
    if(fusion.empty())return;
    auto& ref=fusion[0];
    if(!ref.first) gpu->loadShader(fxshader::Rgb,ref.first);
    if(!ref.second) gpu->loadShader(fxshader::RgbPair,ref.second);
    auto& s=fusion.at(i);
    gpu->packRgb=s.first?s.first:ref.first;
    gpu->packRgbPair=s.second?s.second:ref.second;
}
