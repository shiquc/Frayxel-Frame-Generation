        uint w,h;
#ifdef HALF_INPUT
        luma.GetDimensions(w,h);
        [unroll] for (uint j=0;j<4;j++) {
            uint2 at=min(id*2+uint2(j&1,j>>1),uint2(w-1,h-1));
            contrast+=abs(luma[at]-mean);
        }
#else
        combined.GetDimensions(w,h);
        [unroll] for (uint j=0;j<4;j++) {
            uint2 delta=j==0 ? uint2(0,1) : j==1 ? uint2(2,0) : j==2 ? uint2(1,3) : uint2(3,2);
            contrast+=abs(combined[min(id*4+delta,uint2(w-1,h-1))].xy-mean);
        }
#endif
        contrast*=0.5;
