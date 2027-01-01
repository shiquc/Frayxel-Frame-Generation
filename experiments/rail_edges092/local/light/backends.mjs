// Standard SDR texture probes on a private three-backend build.
// node backends.mjs <build/Release> <repo/build> <adapter>
import {spawnSync} from 'node:child_process';
import {join} from 'node:path';
import {openSync,readSync,closeSync,readFileSync,writeFileSync,mkdtempSync,rmSync,rmdirSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {tmpdir} from 'node:os';
const [dll,cache,adapter,output='light-backends.csv']=process.argv.slice(2);
let pixels;
const dir=mkdtempSync(join(tmpdir(),'rail-pairs-'));
const log=['scene,n,start,api,adapter,card,frames,mae,max,changedPixels,stripError,over8,x,y,phase,referenceTag'];
function get(fd,j,skip) {
    const rgb=Buffer.alloc(pixels*3);
    assert.equal(readSync(fd,rgb,0,rgb.length,skip+j*rgb.length),rgb.length);
    return rgb;
}
try {
    for(const [scene,n,start] of [['c374417',2,30],['s196949_670',4,28],['s196949_670',6,30],['overlay',6,0]]){
        const overlay=scene==='overlay',w=overlay?800:1920,h=overlay?448:1080;
        pixels=w*h;
        const metal=scene==='c374417',skip=metal?128:0;
        const fd=openSync(overlay?'reserve.raw':metal?join(cache,'rail-trigger092','c374417.npy'):scene+'.rgb','r');
        const pair=Buffer.alloc(8*pixels,255);
        for(const [i,j] of [start,start+n].entries()){
            const src=get(fd,overlay?i:j,skip);
            for(let p=0;p<pixels;p++) for(let c=0;c<3;c++)pair[4*(i*pixels+p)+c]=src[3*p+c];
        }
        const ref=get(fd,overlay?2:31,skip);
        const tags=Buffer.alloc(pixels);
        if(overlay)assert.equal(readSync(fd,tags,0,pixels,pixels*9),pixels);
        closeSync(fd);
        writeFileSync(join(dir,'pair.bin'),pair);
        let base;
        for(const api of ['d3d11','d3d12','vk']){
            const proc=spawnSync(join(dll,'sdr_'+api+'.exe'),[adapter,String(w),String(h),'rgba8',String(n),'pair.bin',api+'.bin'],{cwd:dir,encoding:'utf8',timeout:90000});
            assert.equal(proc.status,0,proc.stderr);
            const rgba=readFileSync(join(dir,api+'.bin'));
            assert.equal(rgba.length,pixels*4*(n-1));
            base??=rgba;
            let sum=0,max=0,changes=0,strip=0,peak=0,over8=0;
            for(let i=0;i<pixels*(n-1);i++){
                assert.equal(rgba[i*4+3],255);
                let changed=false,large=false;
                for(let c=0;c<3;c++){
                    const p=i*4+c,d=Math.abs(rgba[p]-base[p]);
                    sum+=d;if(d>max){max=d;peak=i}changed||=d>0;large||=d>8;
                }
                if(changed)changes++;
                if(large)over8++;
                if(Math.floor(i/pixels)!==(overlay?0:30-start))continue;
                const p=i%pixels,x=p%w,y=Math.floor(p/w);
                const inside=overlay?tags[p]===1:metal?(x>=16&&x<=700&&Math.abs((y-244)*171-7*(x-16))<=56*171):
                    (x>=1612&&x<=1912&&Math.abs((y-440)*75-10*(x-1612))<=2700);
                if(inside)for(let c=0;c<3;c++)strip+=Math.abs(rgba[4*i+c]-ref[3*p+c]);
            }
            log.push([scene,n,start,api,adapter,proc.stderr.trim().replace(/[\r\n,]/g,' '),n-1,sum/(pixels*(n-1)*3),max,changes,strip,over8,peak%w,Math.floor((peak%pixels)/w),Math.floor(peak/pixels)+1,overlay?tags[peak%pixels]:-1].join(','));
        }
    }
    writeFileSync(output,log.join('\n')+'\n');
    console.log(log.join('\n'));
} finally {
    // This is the unique temporary output directory created above.
    for(const output of ['pair','d3d11','d3d12','vk']) rmSync(join(dir,output+'.bin'),{force:true});
    rmdirSync(dir);
}
