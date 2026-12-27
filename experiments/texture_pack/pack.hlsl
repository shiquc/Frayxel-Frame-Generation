// t6 holds full-resolution luma at level 2, then the packed parent at 3 and 4.
Texture2D<float4> combined : register(t6);
RWTexture2D<float4> packedOut : register(u3);

void preparePair(uint2 id,float2 mean,float2 uv) {
    float2 contrast=0;
    if (passValue==2) {
        uint w,h;
        combined.GetDimensions(w,h);
        [unroll] for(uint y=0;y<4;y++)
            [unroll] for(uint x=0;x<4;x++)
                contrast+=abs(combined[min(4*id+uint2(x,y),uint2(w-1,h-1))].xy-mean);
        contrast*=2.0/16;
    } else {
        contrast=combined.SampleLevel(linearClamp,uv,0).zw;
    }
    packedOut[id]=float4(mean,contrast);
}
