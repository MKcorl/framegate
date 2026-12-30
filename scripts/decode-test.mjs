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

 // +faststart places the full sample table before the media. Stopping exactly
 // at a packet boundary can yield a clean decoder EOF even with -xerror.
 // Intra-only encoding makes the 11 surviving packets independently playable.
 const intact=join(d,'intra.mp4'), boundary=join(d,'boundary.mp4');
 const gray=Buffer.alloc(160*90*30,20);
 // Two active frames satisfy the full-scan motion rule. Index 7 also lies
 // on both sampling grids. Isolate truncation from the separate flash test.
 gray.fill(200,6*160*90,8*160*90);
 const enc=spawnSync('ffmpeg',['-v','error','-f','rawvideo','-pix_fmt','gray',
   '-s','160x90','-r','30','-i','-','-c:v','libx264','-crf','0','-g','1',
   '-pix_fmt','yuv420p','-movflags','+faststart',intact],
   {input:gray,encoding:'utf8',timeout:30000});
 assert.equal(enc.status,0,enc.stderr);
 function inspect(file){
   const result=spawnSync('ffprobe',['-v','error','-select_streams','v:0',
     '-count_frames','-show_entries','stream=nb_frames,nb_read_frames,duration:packet=pos,flags',
     '-of','json',file],{encoding:'utf8',timeout:30000});
   assert.equal(result.status,0,result.stderr);
   return JSON.parse(result.stdout);
 }
 const original=inspect(intact);
 assert.equal(Number(original.streams[0].nb_read_frames),30);
 const offset=Number(original.packets[11].pos);
 const bytes=readFileSync(intact);
 assert.ok(Number.isSafeInteger(offset)&&offset>0&&offset<bytes.length);
 writeFileSync(boundary,bytes.subarray(0,offset));
 const [short]=inspect(boundary).streams;
 assert.deepEqual([Number(short.nb_frames),Number(short.nb_read_frames),Number(short.duration)],[30,11,1]);
 const metadata=pre([p,boundary]);
 assert.equal(metadata.status,0,metadata.stderr+metadata.stdout);
 assert.equal(JSON.parse(metadata.stdout).passed,true);
 const loop=join(d,'loop.json');
 writeFileSync(loop,JSON.stringify({...JSON.parse(readFileSync(p,'utf8')),motion_min:.05,seam_max:.015}));
 for(const args of [[p],[loop],['--scan-motion',loop]]){
   const pair=pre(['--strict-decode',...args,intact,boundary]);
   assert.equal(pair.status,2,pair.stderr+pair.stdout);
   const rows=pair.stdout.trim().split(/\r?\n/).map(JSON.parse);
   assert.deepEqual(rows.map(row=>row.passed),[true,false],pair.stdout);
   // Some FFmpeg versions already diagnose early EOF. Either outcome is safe.
   assert.ok(rows[1].findings.some(f=>f.level==='error'&&(
     f.code==='video.frame_count'||(f.code==='collector.error'&&/ffmpeg|ffprobe/i.test(f.detail))
   )),pair.stdout);
 }
 console.log('Packet-boundary truncation (11/30 frames) rejected in all three strict modes.');

 // A lossless cut between keyframes keeps decoder pre-roll. These packets
 // belong to the MP4 sample table but the edit list excludes them from display.
 const source=join(d,'long-gop.mp4'), trimmed=join(d,'trimmed.mp4');
 for(const args of [
   ['-f','lavfi','-i','testsrc2=s=160x90:r=30:d=3','-c:v','libx264','-g','90',
     '-bf','0','-pix_fmt','yuv420p','-movflags','+faststart',source],
   ['-ss','0.5','-i',source,'-t','1','-c','copy','-movflags','+faststart',trimmed],
 ]){
   const cut=spawnSync('ffmpeg',['-v','error',...args],{encoding:'utf8',timeout:30000});
   assert.equal(cut.status,0,cut.stderr);
 }
 const edit=inspect(trimmed), stream=edit.streams[0];
 const discarded=edit.packets.filter(packet=>packet.flags.includes('D')).length;
 assert.equal(Number(stream.duration),1);
 assert.equal(Number(stream.nb_read_frames),30);
 assert.ok(discarded>0);
 assert.equal(edit.packets.length,Number(stream.nb_frames));
 assert.equal(edit.packets.length-discarded,30);
 const edited=pre(['--strict-decode',p,trimmed]);
 assert.equal(edited.status,0,edited.stderr+edited.stdout);
 assert.equal(JSON.parse(edited.stdout).passed,true);
 console.log('Valid MP4 edit-list pre-roll is not counted as missing video.');
}finally{rmSync(d,{recursive:true,force:true});}
