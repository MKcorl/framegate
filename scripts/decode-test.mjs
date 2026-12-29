import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const d=mkdtempSync(join(tmpdir(),'framegate-decode-'));
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
try{
 const p=join(d,'profile.json'),v=join(d,'intact.mp4'),bad=join(d,'truncated.mp4');
 writeFileSync(p,JSON.stringify({name:'decode-fixture',width:160,height:90,fps:30,duration_min:.99,duration_max:1.1,max_bytes:1e6,video_codec:'h264',pixel_format:'yuv420p',audio_policy:'forbid',motion_min:0,seam_max:0}));
 const r=spawnSync('ffmpeg',['-v','error','-y','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=1','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',v],{encoding:'utf8',timeout:30000});
 assert.equal(r.status,0,r.stderr);
 const data=readFileSync(v);writeFileSync(bad,data.subarray(0,Math.floor(data.length*.7)));
 function pre(args){return spawnSync(process.execPath,[script,'--jsonl',...args],{encoding:'utf8',timeout:30000});}
 const base=pre([p,bad]);assert.equal(base.status,0,base.stderr+' '+base.stdout);
 const strict=pre(['--strict-decode',p,v,bad]);assert.equal(strict.status,2,strict.stderr);
 const [a,b]=strict.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.equal(a.passed,true);assert.equal(b.passed,false);assert.ok(b.findings.some(f=>f.code==='collector.error'&&f.detail.includes('ffmpeg')));
 console.log('Intact media passes; metadata-only misses truncated payload; strict decoding rejects it.');
}finally{rmSync(d,{recursive:true,force:true});}
