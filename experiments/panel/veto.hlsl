// Use a longer probe to tell a flat interior from a textured moving surface.
        float4 v = atGrid(pos);
        float3 ba = colorAt(pos+v.xy,true);
        float3 bb = colorAt(pos+v.zw,false);
        float2 d1 = abs(luma[int2(pos)+int2(3,3)]-center);
        float2 d2 = abs(luma[int2(pos)-int2(3,3)]-center);
        float near = min(max(dx.x,dx.y),max(dy.x,dy.y));
        bool edge = delta < 0.062 && near < 0.075 &&
                    min(max(dx.x,dy.x),max(dx.y,dy.y)) > 0.16;
        bool smooth = delta < 0.26 && max(flat,max(d1.x+d2.x,d1.y+d2.y)) < 0.072;
        if (!edge && !smooth) continue;
        // If a displaced sample explains either endpoint, retain normal flow.
        if (min(difference(ca,ba),difference(cb,bb)) < 0.065) continue;
