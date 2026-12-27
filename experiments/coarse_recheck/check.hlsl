// Inspect four coarse luminance differences per cell. Keep opposite
// signs separate, since uniform brightening and dimming are symmetric.
#ifdef FLASH
groupshared uint signs;
void addSigns(float2 p) {
    uint packed = 0;
    [unroll] for (int i=0;i<4;i++) {
        float2 offset = 2.0*float2(i&1,i>>1)-1;
        float2 ab=luma.SampleLevel(linearClamp,(p+0.5+offset)/size,0);
        packed += uint(ab.y-ab.x>0.030) + 256u*uint(ab.x-ab.y>0.030);
    }
    InterlockedAdd(signs,packed);
}
#endif

#ifdef CHECK
// t3 is unused by the coarsest pass. The probe binds the existing 1/8
// luminance texture there. Use the actual size for odd image dimensions.
float detail(float2 p,float2 d,bool rev,float2 inv) {
    float best=1e6;
    [loop] for (int i=0;i<25;i++) {
        float2 shift=4*d+float2(i%5-2,i/5-2);
        float2 sum=0;
        [unroll] for (int j=0;j<9;j++) {
            float2 q=4*(p+0.5)+float2(5.5,6.5)*float2(j%3-1,j/3-1);
            float2 a=vectors.SampleLevel(linearClamp,q*inv,0).xy;
            float2 b=vectors.SampleLevel(linearClamp,(q+shift)*inv,0).xy;
            sum+=abs(a-b.yx);
        }
        best=min(best,rev?sum.y:sum.x);
    }
    return best;
}
float2 validateMove(float2 p,float2 before,float2 after,bool rev) {
    [branch] if (all(before==after)) return before;
    uint w,h;
    vectors.GetDimensions(w,h);
    float2 inv=1.0/float2(w,h);
    float a=detail(p,before,rev,inv);
    float b=detail(p,after,rev,inv);
    return b+0.01 < 0.90*a ? after : before;
}
#endif
