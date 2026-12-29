import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {performance} from 'node:perf_hooks';
const d=mkdtempSync(join(tmpdir(),'framegate-metadata-bench-'));
try {
 const file=join(d,'fixture.mp4');
 const render=spawnSync('ffmpeg',['-v','error','-y','-f','lavfi','-i','testsrc2=size=640x360:rate=30:duration=15','-c:v','libx264','-pix_fmt','yuv420p','-an',file],{timeout:60000});assert.equal(render.status,0);
 const times={metadata:[],count:[]};let reference;
 for(let i=0;i<5;i++) for(const count of i%2?[true,false]:[false,true]) {
  const args=['-v','error',...(count?['-count_frames']:[]),'-show_streams','-show_format','-print_format','json',file];
  const start=performance.now();const r=spawnSync('ffprobe',args,{timeout:60000,encoding:'utf8'});times[count?'count':'metadata'].push(performance.now()-start);assert.equal(r.status,0);
  const j=JSON.parse(r.stdout);const v=j.streams[0];const essential=[v.codec_name,v.width,v.height,v.avg_frame_rate,j.format.duration,j.format.size];
  if(reference)assert.deepEqual(essential,reference);else reference=essential;
  if(count) assert.equal(Number(v.nb_read_frames),450);
 }
 const med=x=>x.sort((a,b)=>a-b)[2];console.log(JSON.stringify({fixture:'640x360 15s 30fps',samples:5,metadata_ms:med(times.metadata),count_ms:med(times.count),same_measurements:true}));
}finally{rmSync(d,{recursive:true,force:true});}
