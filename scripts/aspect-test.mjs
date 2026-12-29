import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const d=mkdtempSync(join(tmpdir(),'framegate-aspect-'));
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
try{
 const p=join(d,'profile.json');
 writeFileSync(p,JSON.stringify({name:'sar-fixture',width:160,height:90,fps:30,duration_min:.99,duration_max:1.1,max_bytes:1e6,video_codec:'h264',pixel_format:'yuv420p',audio_policy:'forbid',motion_min:0,seam_max:0}));
 const paths=[];
 for(const sar of ['1/1','4/3']){
   const v=join(d,sar.replace('/','-')+'.mp4');paths.push(v);
   const f=spawnSync('ffmpeg',['-v','error','-y','-f','lavfi','-i','color=c=blue:s=160x90:r=30:d=1','-vf','setsar='+sar,'-c:v','libx264','-pix_fmt','yuv420p',v],{encoding:'utf8',timeout:30000});assert.equal(f.status,0,f.stderr);
 }
 const r=spawnSync(process.execPath,[script,'--jsonl',p,...paths],{encoding:'utf8',timeout:30000});
 assert.equal(r.status,2,r.stderr);const [a,b]=r.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.equal(a.passed,true);assert.equal(b.passed,false);assert.ok(b.findings.some(f=>f.code==='video.sar'));
 console.log('2/2 encoded square/anamorphic pixel aspect checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
