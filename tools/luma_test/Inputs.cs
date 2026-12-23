using System;
using System.IO;
using System.IO.Compression;

partial class Bench {
    const int W=1920, H=1080, Frame=W*H*4, Small=641*359;
    static byte[][] Frames(string tag) {
        var frames=new byte[5][];
        if (tag.StartsWith("clip")) {
            using(var f=new GZipStream(File.OpenRead(Path.Combine(root,"samples",tag+".gz")),CompressionMode.Decompress)) {
                for(int i=0; i<5; ++i) {
                    frames[i]=new byte[Frame];
                    for(int k=0; k<Frame;) {
                        int n=f.Read(frames[i],k,Frame-k);
                        if(n==0) throw new InvalidDataException();
                        k+=n;
                    }
                }
                if(f.ReadByte()!=-1) throw new InvalidDataException();
            }
            return frames;
        }
        for(int t=0;t<5;++t) {
            byte[] a=frames[t]=new byte[Frame];
            for(int y=0,p=0;y<H;++y) for(int x=0;x<W;++x,p+=4) {
                int u=x+512+t*(tag=="pan"?23:5), v=y+256+t*2;
                int dx=x-930+t*13, dy=y-550-t*4;
                bool near=tag!="pan" && (dx*dx+dy*dy<94000 || Math.Abs(dx+dy/3)<13);
                if (near) {u=dx+1600; v=dy+900;}
                int z=unchecked(((u/15)*15731 ^ (v/13)*789221)*1376312589);
                int k=((z>>7)&31)+((u/83+v/71)%2)*24+((u+v)/3%55);
                bool stripe=tag=="fine" && (u%11<2 || v%25==0);
                a[p]=(byte)(stripe?244:k+(near?110:32));
                a[p+1]=(byte)(stripe?214:k+(near?40:72));
                a[p+2]=(byte)(stripe?90:k+(near?12:109));
                a[p+3]=255;
                if ((Math.Abs(x-960)<2 && Math.Abs(y-540)<19) ||
                    (Math.Abs(y-540)<2 && Math.Abs(x-960)<19) ||
                    (y>990 && y<1007 && x>108 && x<410 && x%18<14))
                    a[p]=a[p+1]=a[p+2]=255;
            }
        }
        return frames;
    }

    static void SmallPair(string format) {
        ushort[] levels={0xb800,0,0x3000,0x3800,0x3c00,0x4000,0x4400,0x4800,0x4a00};
        using(var f=new BinaryWriter(File.Create(Path.Combine(tmp,"in.bin")))) {
            for(int t=0;t<2;++t) for(int y=0;y<359;++y) for(int x=0;x<641;++x) {
                int u=x+t*15, k=(u*3+y*5+39*((u/13)^(y/9)))%1024;
                if(format=="scrgb") {
                    for(int c=0;c<3;++c) f.Write(levels[((k/64)+c)%levels.Length]);
                    f.Write((ushort)0x3c00);
                } else if(format=="hdr10") {
                    f.Write((uint)(k|(((k+97)%1024)<<10)|(((k+194)%1024)<<20))|0xc0000000u);
                } else {
                    f.Write((uint)((k>>2)|(((k+97)%1024>>2)<<8)|(((k+194)%1024>>2)<<16))|0xff000000u);
                }
            }
        }
    }

    // Whole-frame RGB SSE, absolute error, and L1 on strong reference edges.
    static long[] Score(byte[] data, byte[][] truth, int rate) {
        long sse=0,l1=0,edge=0;
        for(int slot=1;slot<rate;++slot) {
            byte[] b=truth[slot];
            int off=(slot-1)*Frame;
            bool left=true,right=true;
            for(int i=0;i<Frame;i+=4) {
                if(data[off+i+3]!=255) throw new Exception("alpha");
                bool strong=i>=W*4 && i%(W*4)!=0 &&
                    (Math.Abs(b[i+1]-b[i-3])+Math.Abs(b[i+1]-b[i+1-W*4])>=32);
                for(int c=i;c<i+3;++c) {
                    int v=data[off+c],d=v-b[c];
                    if(v!=truth[0][c]) left=false;
                    if(v!=truth[rate][c]) right=false;
                    sse+=d*d;
                    l1+=Math.Abs(d);
                    if(strong) edge+=Math.Abs(d);
                }
            }
            if(left||right) throw new Exception("repeated_endpoint");
        }
        return new long[]{sse,l1,edge};
    }
}
