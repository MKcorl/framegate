import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
const d=mkdtempSync(join(tmpdir(),'framegate-audio-'));
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
try {
 const profile=join(d,'profile.json');
 writeFileSync(profile,JSON.stringify({name:'audio-fixture',width:160,height:90,fps:30,duration_min:.99,duration_max:1.1,max_bytes:1000000,video_codec:'h264',pixel_format:'yuv420p',audio_policy:'require',motion_min:0,seam_max:0}));
 const yes=join(d,'with-audio.mp4'),no=join(d,'without-audio.mp4');
 const common=['-v','error','-y','-f','lavfi','-i','color=c=blue:s=160x90:r=30:d=1'];
 for(const [file,extra] of [[yes,['-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=1','-c:a','aac','-shortest']],[no,['-an']]]){
  const r=spawnSync('ffmpeg',[...common,...extra,'-c:v','libx264','-pix_fmt','yuv420p',file],{encoding:'utf8',timeout:30000});assert.equal(r.status,0,r.stderr);
 }
 const r=spawnSync(process.execPath,[script,'--jsonl',profile,yes,no],{encoding:'utf8',timeout:30000});assert.equal(r.status,2,r.stderr);
 const [a,b]=r.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.equal(a.passed,true,JSON.stringify(a));assert.equal(b.passed,false);assert.ok(b.findings.some(f=>f.code==='audio.required'));
 console.log('2/2 real encoded audio acceptance checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
