// One pair of UNORM8 contrast values per level, starting at quarter resolution.
Texture2D<float2> detailIn : register(t6);
RWTexture2D<float2> detailOut : register(u3);

void writeDetail(uint2 id, float2 mean, float2 uv) {
    if (passValue == 2) {
        uint w,h;
        detailIn.GetDimensions(w,h);
        float2 s=0;
        [unroll] for(uint y=0;y<4;y++)
            [unroll] for(uint x=0;x<4;x++)
                s+=abs(detailIn[min(4*id+uint2(x,y),uint2(w-1,h-1))]-mean);
        detailOut[id]=s*(2.0/16);
    } else {
        detailOut[id]=detailIn.SampleLevel(linearClamp,uv,0);
    }
}

float2 textureDifference(float2 p,float2 d) {
    float2 a=detailIn.SampleLevel(linearClamp,p/size,0);
    float2 b=detailIn.SampleLevel(linearClamp,(p+d)/size,0);
    return abs(a-b.yx);
}
