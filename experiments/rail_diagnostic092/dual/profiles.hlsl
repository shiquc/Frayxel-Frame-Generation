// One group per 16-pixel cell. Keep the shipping optical flow untouched.
// Both search directions use the same 135 horizontal gradient pairs.
cbuffer Shape : register(b0) { uint2 size; uint2 unused; }
Texture2D<float4> first : register(t0);
Texture2D<float4> last : register(t1);
RWTexture2D<float4> extra : register(u0);
groupshared float2 grad[135], costs[97];
groupshared float2 energy[97];
float2 luminance(int2 p) {
    float3 weights=float3(.25,.5,.25);
    return float2(dot(first[p].rgb,weights),dot(last[p].rgb,weights));
}
float2 match(int d) {
    float peak=-2;
    int winner=0;
    [loop] for(int i=0;i<97;i++) {
        float score=costs[i][d];
        if(score>peak) { winner=i; peak=score; }
    }
    if(peak<.58)return 0;
    float next=-2;
    [loop] for(int k=0;k<97;k++)
        if(abs(k-winner)>2)next=max(next,costs[k][d]);
    float dx=winner-48;
    if(winner>0 && winner<96) {
        float l=costs[max(0,winner-1)][d],r=costs[min(96,winner+1)][d];
        if(min(l,r)>-2)dx+=clamp(.5*(r-l)/max(.001,2*peak-l-r),-.5,.5);
    }
    float trust=smoothstep(.58,.89,peak)*smoothstep(.018,.14,peak-next)
              *smoothstep(.024,.074,energy[winner][d]);
    return float2(d==0?dx:-dx,trust);
}
[numthreads(144,1,1)]
void main(uint3 group:SV_GroupID,uint lane:SV_GroupIndex) {
    int2 p=min(int2(group.xy)*16+8,int2(size)-1);
    if(all(min(p,int2(size)-1-p)>=112)) {
        if(lane==0)extra[group.xy]=0;
        return;
    }
    if(lane<135){
        int x=p.x+int(lane)-67;
        float2 g=0;
        if(x>0 && x<int(size.x)-1){
            [unroll] for(int k=-6;k<=6;k+=3){
                int y=clamp(p.y+k,0,int(size.y)-1);
                g+=luminance(int2(x+1,y))-luminance(int2(x-1,y));
            }
        }
        grad[lane]=g*.2;
    }
    GroupMemoryBarrierWithGroupSync();
    if(lane<97){
        int dx=int(lane)-48;
        int lo=max(1-min(p.x,p.x+dx),-19);
        int hi=min(int(size.x)-2-max(p.x,p.x+dx),19);
        float2 xx=0, yy=0, xy=0;
        if(hi-lo>=15 && p.x+dx>=0 && p.x+dx<int(size.x)){
            [loop] for(int t=lo;t<=hi;t++){
                float2 a=grad[67+t],b=grad[67+t+dx].yx;
                xx+=a*a; yy+=b*b; xy+=a*b;
            }
        }
        energy[lane]=sqrt(min(xx,yy)/float(max(1,hi-lo+1)));
        costs[lane]=xy*rsqrt(max(1e-10,xx*yy));
    }
    GroupMemoryBarrierWithGroupSync();
    if(lane==0)extra[group.xy]=float4(match(0),match(1));
}
