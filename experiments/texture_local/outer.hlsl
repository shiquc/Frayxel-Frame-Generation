// Probe the area outside the 9-tap cross. A compact object may occupy
// the entire center even though most of its surroundings stay put.
float quietSurround(int2 p) {
    float quiet=0;
    [unroll] for (int k=-1;k<=1;++k) {
        [unroll] for (int signIndex=0;signIndex<2;++signIndex) {
            int side=signIndex==0 ? -6 : 6;
            [unroll] for (int axis=0;axis<2;++axis) {
                int2 d=axis==0 ? int2(side,4*k) : int2(4*k,side);
                float4 s=combined.Load(int3(clamp(p+d,int2(0,0),int2(size)-1),0));
                quiet+=max(abs(s.x-s.y),0.5*abs(s.z-s.w))<=5.0/255.0 ? 1 : 0;
            }
        }
    }
    return quiet;
}
