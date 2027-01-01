// Run from the external probe directory, with the three baseline CLIs in bundle.
import {readFileSync,writeFileSync,copyFileSync,existsSync,unlinkSync,openSync,readSync,closeSync} from 'node:fs';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
const [bundle,card,report,...variants]=process.argv.slice(2);
const n=800*448,pt=8*800+113,raw=readFileSync('reserve.raw'),pair=Buffer.alloc(n*8,255);
assert.equal(raw.length,10*n);
for(let p=0;p<2*n;p++)raw.copy(pair,4*p,3*p,3*p+3);
writeFileSync('pair.bin',pair);
const fd=openSync('c191705_654.rgb','r');
const ref=Buffer.alloc(3);
assert.equal(readSync(fd,ref,0,3,3*((28*1080+328)*1920+673)),3);
closeSync(fd);
const truth=Buffer.alloc(800*80*3*5);
const stream=openSync('c191705_654.rgb','r');
for(let j=0;j<5;j++)for(let y=0;y<80;y++)assert.equal(readSync(stream,truth,(j*80+y)*2400,2400,3*(((25+j)*1080+320+y)*1920+560)),2400);
closeSync(stream);
const out=['adapter,variant,api,phase,r,g,b,trueR,trueG,trueB,max11,over8vs11,max12,over8vs12,changedVsSameApi,peakX11,peakY11,upper80,maxAligned,largeAligned,rails1,maxVsPair12'];
function run(api,variant) {
    const orig=variant==='official', target={d3d11:'probe.cso',d3d12:'paired.probe',vk:'paired.spirv'}[api];
    const file=variant+'.'+api+'.bin';
    if(!orig && variant!=='control')copyFileSync(variant.includes('.')?variant:variant+{d3d11:'.dxbc',d3d12:'.dxil',vk:'.spv'}[api],target);
    const extras=[];
    if(variant==='combined'||variant==='economy'){
        for(const pass of ['line_correct','line_consensus']) {
            const src=pass+{d3d11:'.dxbc',d3d12:'.dxil',vk:'.spv'}[api];
            const dst=pass+{d3d11:'.dxbc',d3d12:'.probe',vk:'.spirv'}[api];
            if(src!==dst){copyFileSync(src,dst);extras.push(dst)}
            else {copyFileSync(pass+'.cso',dst);extras.push(dst)}
        }
    }
    try {
        const cmd=join(orig?bundle:'probe/Release','sdr_'+api+'.exe');
        const t=spawnSync(cmd,[card,'800','448','rgba8','6','pair.bin',file],{encoding:'utf8',timeout:60000});
        assert.equal(t.status,0,t.stderr);
        const bytes=readFileSync(file);
        assert.equal(bytes.length,n*4*5);return bytes;
    } finally {for(const path of extras)unlinkSync(path);if(!orig && existsSync(target))unlinkSync(target)}
}
const base=Object.fromEntries(['d3d11','d3d12','vk'].map(api=>[api,run(api,'official')]));
for(const variant of ['official',...variants]){
    const orig=variant==='official';
    let own,peer;
    for(const api of orig||!variant.includes('.')?Object.keys(base):variant.endsWith('.dxil')?['d3d12']:['d3d11','d3d12']){
        const image=orig?base[api]:run(api,variant);
        if(api==='d3d12')peer=image; own??=image; if(variant==='control')assert(image.equals(base[api]));
        for(let j=0;j<5;j++){
            let rails=0,peerMax=0,top=0,peak=0,large=0,m=0,l=0,a=0,b=0,c=0,i=0;
            for(let p=0;p<n;p++){
                let ownErr=0,e=0,f=0,g=0;
                for(let k=4*(j*n+p);k<4*(j*n+p)+3;k++){
                    e=Math.max(e,Math.abs(image[k]-base.d3d11[k]));
                    f=Math.max(f,Math.abs(image[k]-base.d3d12[k]));
                    g|=image[k]^base[api][k];
                    if(j===0&&raw[9*n+p]===1)rails+=Math.abs(image[k]-raw[6*n+3*p+k%4]);
                    if(peer)peerMax=Math.max(peerMax,Math.abs(image[k]-peer[k]));
                    if(p<800*80)top+=Math.abs(image[k]-truth[(j*800*80+p)*3+k%4]);
                    ownErr=Math.max(ownErr,Math.abs(image[k]-own[k]));
                }
                peak=Math.max(peak,ownErr);large+=ownErr>8; if(e>m){m=e;i=p}
                l=Math.max(l,f);a+=e>8;b+=f>8;c+=g!==0;
            }
            const offset=4*(j*n+pt);
            const row=[card,variant,api,j+1,...image.subarray(offset,offset+3),...(j===3?ref:['','','']),m,a,l,b,c,i%800,Math.floor(i/800),top,peak,large,j===0?rails:'',peerMax].join(',');
            out.push(row);
            if(j===3)console.log(row);
        }
    }
}
writeFileSync(report,out.join('\n')+'\n');
