        // A stable, straight rim can share its colour with one displaced point.
        // Interior samples need stronger evidence of a flat, attenuated signal.
        float4 v = atGrid(pos);
        float3 ba = colorAt(pos+v.xy,true);
        float3 bb = colorAt(pos+v.zw,false);
        float2 tangent = min(dx,dy);
        bool rim = delta<0.065 && min(max(dx.x,dx.y),max(dy.x,dy.y)) < 0.082 &&
                   min(max(dx.x,dy.x),max(dx.y,dy.y))>0.095;
        float2 diag = abs(luma[int2(pos)+int2(3,3)]-center)+abs(luma[int2(pos)-int2(3,3)]-center);
        bool flatField = delta<0.26 && max(flat,max(diag.x,diag.y))<0.08;
        float agree = max(difference(ca,ba),difference(cb,bb));
        if (!rim && (!flatField || agree<0.065)) continue;
