// A long contour needs support in cells on both sides of the line.
// Measure the strength of aligned changes across three rows or columns.
float2 contourFix(float2 p,bool reverse,float2 best,float cost,float spacing,float yaw) {
    if (yaw==0) return best;
    float2 ray=(p+0.5-0.5*size)/size.x;
    float2 shift=(projectRay(ray,reverse?-yaw:yaw)-ray)*size.x;
    if (any(p+shift<3) || any(p+shift>=size-3) || length(best-shift)<2) return best;
    float2 dx=float2(spacing,0),dy=dx.yx;
    float3 profileX=0,profileY=0;
    [unroll] for(int k=-1;k<=1;k++){
        [unroll] for(int j=-2;j<=2;j++){
            float2 a=luma.SampleLevel(linearClamp,(p+0.5+j*dx+k*dy)/size,0);
            float2 b=luma.SampleLevel(linearClamp,(p+0.5+j*dy+k*dx)/size,0);
            float w=reverse?a.y:a.x, z=reverse?b.y:b.x;
            profileX+=float3(j<0?w:0,j==0?2*w:0,j>0?w:0);
            profileY+=float3(j<0?z:0,j==0?2*z:0,j>0?z:0);
        }
    }
    float3 span=max(abs(profileX-profileX.yzx),abs(profileY-profileY.yzx));
    float edge=max(span.x,max(span.y,span.z))/6;
    float raw=patchCost(p,best,reverse,spacing);
    if (edge<0.026 || raw<0.19) return best;
    float2 corrected=checkYaw(p,reverse,best,cost,spacing,yaw);
    return corrected;
}
