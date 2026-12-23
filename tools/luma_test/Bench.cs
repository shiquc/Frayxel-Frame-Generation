using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Runtime.InteropServices;

partial class Bench {
    static string root=AppDomain.CurrentDomain.BaseDirectory;
    static string token=Guid.NewGuid().ToString("N").Substring(0,8);
    static string tmp=Path.Combine(root,"work-"+token);
    static string output=Path.Combine(tmp,"out.bin");
    static StreamWriter log;
    static string api,card,stage;
    static int errors,rows,devices;
    static readonly Encoding utf=new UTF8Encoding(false);
    [DllImport("kernel32.dll")] static extern uint SetErrorMode(uint flags);

    static void Write(params object[] parts) {
        log.WriteLine(String.Join("\t",parts));
    }
    static void Fail(Exception e) {
        ++errors;
        string why=e.GetType()==typeof(Exception)?e.Message:e.GetType().Name;
        Write("ERROR",api,card,stage,why);
        Console.WriteLine("  未通过  "+stage+"  "+why);
    }
    static string Exec(string bin,string args) {
        var psi=new ProcessStartInfo(Path.Combine(root,bin+".exe"), args);
        psi.WorkingDirectory=tmp;
        psi.UseShellExecute=false;
        psi.CreateNoWindow=true;
        psi.RedirectStandardOutput=psi.RedirectStandardError=true;
        psi.StandardOutputEncoding=utf;
        using(var p=Process.Start(psi)) {
            var read=p.StandardOutput.ReadToEndAsync();
            var err=p.StandardError.ReadToEndAsync();
            if(!p.WaitForExit(120000)) {
                p.Kill();
                p.WaitForExit();
                throw new Exception("timeout");
            }
            if(p.ExitCode!=0) {
                string msg=err.Result.Trim().Split('\n').Last().Trim();
                if(msg.Length>140 || msg.IndexOfAny(new[]{'\\','/',':','\t','\r'})>=0) msg="";
                throw new Exception("code="+p.ExitCode+" "+msg);
            }
            return read.Result.Trim();
        }
    }
    static string Bin(string method,string test) {
        return method+"\\"+test+"_"+api;
    }
    static byte[] Run(string method,string program,string args,int bytes,out string text) {
        File.Delete(output);
        text=Exec(Bin(method,program),card+" "+args);
        if(new FileInfo(output).Length!=bytes) throw new Exception("bad_output_length");
        return File.ReadAllBytes(output);
    }
    static bool Equal(byte[] a,byte[] b) {
        if(a.Length!=b.Length) return false;
        for(int i=0;i<a.Length;++i) if(a[i]!=b[i]) return false;
        return true;
    }
    static string Hash(Stream f) {
        using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    static string Hash(byte[] b) {
        using(var s=new MemoryStream(b)) return Hash(s);
    }
    static double Percentile(double[] samples,double q) {
        var a=samples.OrderBy(x=>x).ToArray();
        double p=q*(a.Length-1);
        int i=(int)p;
        return a[i]+(a[Math.Min(i+1,a.Length-1)]-a[i])*(p-i);
    }
    static string F(double x) {return x.ToString("0.000000");}
    static void Parity(string mode) {
        string args="641 359 "+mode+" 4 in.bin out.bin",test="sdr",text;
        int size=Small*3*(mode=="scrgb"?8:4);
        if(mode=="perf" && api!="d3d11") {
            test="rt";
            args="performance";
        } else {
            SmallPair(mode);
            if(mode=="perf") args="641 359 rgba8 4 in.bin out.bin --fast";
        }
        byte[] a=Run("base",test,args,size,out text);
        byte[] b=Run("two",test,args,size,out text);
        if(mode=="scrgb") for(int i=1;i<a.Length;i+=2)
            if((a[i]&124)==124 || (b[i]&124)==124) throw new Exception("nonfinite");
        Write("PARITY",api,card,mode,Hash(a),Hash(b));
        if(!Equal(a,b)) throw new Exception("byte_mismatch");
    }
    static double Measure(string name,byte[][] frames,int n,bool repeat) {
        using(var f=File.Create(Path.Combine(tmp,"in.bin"))) {
            f.Write(frames[0],0,Frame);
            f.Write(frames[n],0,Frame);
        }
        string format="1920 1080 rgba8 "+n+" in.bin out.bin";
        string lib=api=="d3d11"?"gpu":api;
        string text;
        int size=Frame*(n-1);
        stage=name+"-"+n+"-base";
        byte[] a=Run("base","sdr",format,size,out text);
        stage=name+"-"+n+"-bench";
        byte[] b=Run("two","sdr",format+@" --bench ..\base\frayxel_"+lib+".dll",size,out text);
        var ts=text.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries).Select(Double.Parse).ToArray();
        if(ts.Length!=40 || ts.Any(x=>!(x>0 && x<1000))) throw new Exception("timestamp");
        var ta=ts.Where((x,i)=>i%4==1||i%4==2).ToArray();
        var tb=ts.Where((x,i)=>i%4==0||i%4==3).ToArray();
        double ma=Percentile(ta,.5),mb=Percentile(tb,.5),delta=(mb/ma-1)*100;
        Write("TIMES",api,card,name,n,String.Join(",",ts.Select(F)));
        if(repeat) {
            stage=name+"-"+n+"-repeat";
            byte[] check=Run("two","sdr",format+(api=="d3d11"?" --two":""),size,out text);
            if(!Equal(b,check)) throw new Exception("replay_mismatch");
            Write("PASS",api,card,stage);
        }
        stage=name+"-"+n+"-quality";
        var x1=Score(a,frames,n);
        var x2=Score(b,frames,n);
        long changed=0;
        for(int i=0;i<a.Length;++i) if(a[i]!=b[i]) ++changed;
        Write("ROW",api,card,name,n,F(ma),F(mb),F(Percentile(ta,.95)),F(Percentile(tb,.95)),
              x1[0],x2[0],x1[1],x2[1],x1[2],x2[2],changed,Hash(a),Hash(b));
        ++rows;
        Console.WriteLine("  {0,-8} {1}×   {2,7:F3} → {3,7:F3} ms    {4,7:+0.0;-0.0;0.0}%",name,n,ma,mb,delta);
        return delta;
    }
    static void TestDevice(string[] d) {
        card=d[0]; ++devices;
        Write("DEVICE",api,card,d[1],d[2],d[3]);
        Console.WriteLine("\n"+api.ToUpperInvariant()+"   "+d[3]+"   #"+card);
        var groups=new Dictionary<string,List<double>>();
        foreach(string name in scenes) {
            stage=name;
            try {
                var frames=Frames(name);
                foreach(int n in new[]{2,4}) {
                    double delta=Measure(name,frames,n,name==scenes[0]);
                    string group=(name.StartsWith("clip")?"实录":"合成")+n+"×";
                    if(!groups.ContainsKey(group)) groups[group]=new List<double>();
                    groups[group].Add(delta);
                }
            } catch(Exception e) {
                Fail(e);
                if(stage.EndsWith("-bench")||stage.EndsWith("-base")||e.Message=="timeout") break;
            }
        }
        foreach(var g in groups) {
            double change=Percentile(g.Value.ToArray(),.5);
            Write("MEDIAN",api,card,g.Key,g.Value.Count,F(change));
            Console.WriteLine("  {0}   已完成 {1} 组，耗时中位变化 {2:+0.00;-0.00;0.00}%",g.Key,g.Value.Count,change);
        }
        Console.WriteLine("  正在检查实时接口、HDR 和性能档…");
        foreach(string test in new[]{"base","two","perf","hdr10","scrgb"}) {
            stage=test;
            try {
                if(test=="base"||test=="two") Exec(Bin(test,"rt"),card);
                else Parity(test);
                Write("PASS",api,card,test);
            } catch(Exception e) {Fail(e);}
        }
    }
    static int Main(string[] args) {
        Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
        SetErrorMode(3);
        Console.OutputEncoding=Encoding.UTF8;
        Console.WriteLine("Frayxel  v0.7.5    两层亮度对照    1080p  /  "+edition);
        Console.WriteLine("请接通电源，关闭游戏和录屏。负值表示 GPU 插帧耗时减少。");
        string file="Frayxel-Luma-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+token+".txt";
        int result=2;
        try {
            Directory.CreateDirectory(tmp);
            using(log=new StreamWriter(new FileStream(Path.Combine(root,file),FileMode.CreateNew,FileAccess.Write,FileShare.Read),new UTF8Encoding(true))) {
                log.AutoFlush=true;
                Write("FRAYXEL-LUMA",1,"0.7.5",edition,token,DateTime.UtcNow.ToString("s")+"Z",buildId);
                Write("FIELDS","api","adapter","scene","rate","base_ms","two_ms","base_p95","two_p95","base_sse","two_sse","base_l1","two_l1","base_edge","two_edge","changed_bytes","base_hash","two_hash");
                stage="integrity";
                Console.WriteLine("正在校验文件…");
                try {
                    foreach(var item in files) using(var f=File.OpenRead(Path.Combine(root,item.Key)))
                        if(Hash(f)!=item.Value) throw new Exception("file_mismatch");
                    foreach(var family in new[]{"dxgi","vk"}) {
                        api=family; card="-"; stage="enumerate";
                        try {
                            string list=Exec("list_"+family,"");
                            if(list=="") throw new Exception("no_hardware");
                            foreach(string line in list.Split('\n')) {
                                var d=line.Trim().Split('\t');
                                if(d.Length!=4 || !d[0].All(Char.IsDigit)) throw new Exception("adapter_info");
                                foreach(var backend in (family=="vk"?new[]{"vk"}:new[]{"d3d11","d3d12"})) {
                                    api=backend;
                                    TestDevice(d);
                                }
                            }
                        } catch(Exception e) {Fail(e);}
                    }
                } catch(Exception e) {Fail(e);}
                result=errors==0 && rows>0?0:1;
                Write("END",devices,rows,errors,result==0?"OK":"PARTIAL");
                Console.WriteLine("\n已完成 {0} 组，有 {1} 项未通过。请发回同目录下这份报告\n{2}",rows,errors,file);
            }
        } catch(Exception e) {
            Console.WriteLine("无法写入结果。请完整解压到可写目录，检查可用空间。"+e.GetType().Name);
        } finally {
            try {
                File.Delete(Path.Combine(tmp,"in.bin"));
                File.Delete(output);
                Directory.Delete(tmp);
            } catch(IOException) {} catch(UnauthorizedAccessException) {}
        }
        if(!args.Contains("--batch")&&!Console.IsInputRedirected) {
            Console.WriteLine("按回车键退出。");
            Console.ReadLine();
        }
        return result;
    }
}
