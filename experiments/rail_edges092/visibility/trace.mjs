import {readFileSync,writeFileSync,copyFileSync,unlinkSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
const header=['adapter','variant','api','x','y','j'];
const fields=['motion','start','initial','next','lerp','q'];
for(const side of ['A','B'])for(const stem of fields)for(const dim of ['X','Y'])header.push(side+stem+dim);
header.push('flowX','flowY','backX','backY','aX','aY','bX','bY','aRed','bRed','aMiss','bMiss','aOut','bOut','aCost','bCost','aRepair','bRepair','raw','delta','aOppOut','bOppOut','phase','inv');
const rows=[header];
const adapter=process.argv[2];
for(const variant of ['debug','stable'])for(const [api,ext,target] of [['d3d11','dxbc','probe.cso'],['d3d12','dxil','paired.probe'],['vk','spv','paired.spirv']]){
    copyFileSync(variant+'.'+ext,target);
    try{
        const p=spawnSync('./probe/Release/sdr_'+api+'.exe',[adapter,'800','448','rgba8','6','pair.bin','trace.bin'],{encoding:'utf8'});
        assert.equal(p.status,0,p.stderr);
        const b=readFileSync('trace.bin');
        for(const [x,y,j] of [[113,8,4],[0,180,4],[2,273,2],[1,273,1],[1,229,4],[3,204,2]]){
            const offset=x===113?0:(x+1)*48;
            const values=Array.from({length:48},(_,i)=>b.readFloatLE(4*(((j-1)*448+y)*800+offset+i)));
            rows.push([adapter,variant,api,x,y,j,...values]);
        }
    }finally{unlinkSync(target)}
}
writeFileSync('trace'+adapter+'.csv',rows.map(r=>r.join(',')).join('\n')+'\n');
