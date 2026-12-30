import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const scripts=Object.fromEntries(['preflight','replay'].map(x=>[x,fileURLToPath(new URL('./'+x+'.mjs',import.meta.url))]));
const d=mkdtempSync(join(tmpdir(),'framegate-evidence-'));
const invoke=(key,args)=>spawnSync(process.execPath,[scripts[key],...args],{encoding:'utf8',timeout:30000});
try{
 const p=join(d,'profile.json'),v=join(d,'private filename.mp4'),e=join(d,'evidence.jsonl');
 writeFileSync(p,JSON.stringify({name:'evidence-fixture',width:160,height:90,fps:30,duration_min:.99,duration_max:1.1,max_bytes:1e6,video_codec:'h264',pixel_format:'yuv420p',audio_policy:'forbid',motion_min:0,seam_max:0}));
 const f=spawnSync('ffmpeg',['-v','error','-y','-f','lavfi','-i','color=c=blue:s=160x90:r=30:d=1','-c:v','libx264','-pix_fmt','yuv420p',v],{encoding:'utf8',timeout:30000});assert.equal(f.status,0,f.stderr);
 const first=invoke('preflight',['--jsonl','--evidence',e,p,v,join(d,'missing.mp4')]);assert.equal(first.status,2,first.stderr);
 const contents=readFileSync(e,'utf8');assert.ok(!contents.includes('private filename')&&!contents.includes('missing.mp4'));
 const evidence=JSON.parse(contents);assert.equal(evidence.index,1);assert.equal(evidence.report.passed,true);
 assert.equal(evidence.version,2);
 const replay=invoke('replay',[e]);assert.equal(replay.status,0,replay.stderr);assert.deepEqual(JSON.parse(replay.stdout),{index:1,verified:true,passed:true});
 const repeat=invoke('preflight',['--evidence',e,p,v]);assert.equal(repeat.status,1);assert.equal(readFileSync(e,'utf8'),contents);
 evidence.data.probe.format.size='1';writeFileSync(e,JSON.stringify(evidence)+'\n');
 const bad=invoke('replay',[e]);assert.equal(bad.status,2);assert.match(bad.stderr,/checksum mismatch/);
 console.log('4/4 evidence export, replay, overwrite and tamper checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
