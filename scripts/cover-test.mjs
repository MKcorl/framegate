import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const d=mkdtempSync(join(tmpdir(),'framegate-cover-'));
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
function cmd(args){const r=spawnSync('ffmpeg',['-v','error','-y',...args],{encoding:'utf8',timeout:30000});assert.equal(r.status,0,r.stderr);}
try{
 const p=join(d,'profile.json'),v=join(d,'video.mp4'),art=join(d,'cover.jpg'),withCover=join(d,'with-cover.mp4'),only=join(d,'audio-cover.mp4');
 writeFileSync(p,JSON.stringify({name:'cover-fixture',width:160,height:90,fps:30,duration_min:.99,duration_max:1.1,max_bytes:1e6,video_codec:'h264',pixel_format:'yuv420p',audio_policy:'allow',motion_min:0,seam_max:0}));
 cmd(['-f','lavfi','-i','testsrc2=s=160x90:r=30:d=1','-c:v','libx264','-pix_fmt','yuv420p',v]);
 cmd(['-f','lavfi','-i','color=c=blue:s=160x90:r=30:d=1','-frames:v','1','-c:v','mjpeg',art]);
 cmd(['-i',v,'-i',art,'-map','0:v','-map','1:v','-c','copy','-disposition:v:1','attached_pic',withCover]);
 cmd(['-f','lavfi','-i','sine=frequency=440:duration=1','-i',art,'-map','0:a','-map','1:v','-c:a','aac','-c:v','copy','-disposition:v:0','attached_pic',only]);
 const r=spawnSync(process.execPath,[script,'--jsonl',p,withCover,only],{encoding:'utf8',timeout:30000});
 assert.equal(r.status,2,r.stderr);const [a,b]=r.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.equal(a.passed,true,JSON.stringify(a));assert.ok(a.findings.some(f=>f.code==='video.cover_art'));assert.equal(b.passed,false);assert.ok(b.findings.some(f=>f.code==='video.count'));
 console.log('2/2 real attached artwork versus playable-video checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
