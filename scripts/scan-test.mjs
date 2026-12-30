import {spawnSync} from 'node:child_process';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';

const dir=mkdtempSync(join(tmpdir(),'framegate-scan-'));
const source=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
const replay=fileURLToPath(new URL('./replay.mjs',import.meta.url));
function run(bin,args,status=0,input){
  const r=spawnSync(bin,args,{input,timeout:60000,encoding:'utf8'});
  assert.equal(r.status,status,String(r.error??r.stderr)+r.stdout);
  return r.stdout;
}
try {
  const profile=join(dir,'cycle.json'), evidence=join(dir,'proof.jsonl');
  writeFileSync(profile,JSON.stringify({name:'cycle',width:160,height:90,fps:30,
    duration_min:.99,duration_max:1.01,max_bytes:1000000,video_codec:'h264',
    pixel_format:'yuv420p',audio_policy:'forbid',motion_min:.05,seam_max:.015}));
  const files=[];
  // Known luminance schedules. A six-frame event between indices 0 and 7
  // is invisible at all five legacy sampling positions.
  for(const [name,active] of Object.entries({
    pulse:n=>n>=1&&n<=6, flat:()=>false, cut:n=>n>=15, loop:n=>n>=8&&n<=21
  })){
    const file=join(dir,name+'.mp4');
    const raw=Buffer.concat(Array.from({length:30},(_,n)=>Buffer.alloc(160*90,active(n)?200:20)));
    run('ffmpeg',['-v','error','-f','rawvideo','-pix_fmt','gray','-s','160x90','-r','30','-i','-',
      '-c:v','libx264','-crf','0','-pix_fmt','yuv420p',file],0,raw);
    files.push(file);
  }
  const quick=JSON.parse(run(process.execPath,[source,'--jsonl',profile,files[0]],2));
  assert.ok(quick.findings.some(f=>f.code==='frame.motion'));
  const output=run(process.execPath,[source,'--scan-motion','--evidence',evidence,'--jsonl',profile,...files],2);
  const rows=output.trim().split(/\r?\n/).map(JSON.parse);
  assert.deepEqual(rows.map(r=>r.passed),[true,false,false,true],output);
  assert.equal(rows[0].scan.interior_index,1);
  assert.equal(rows[0].scan.longest_hold,23);
  assert.equal(rows[1].scan.longest_hold,30);
  assert.ok(rows[1].findings.some(f=>f.code==='frame.motion'));
  assert.ok(rows[2].findings.some(f=>f.code==='frame.seam'));
  for(const record of readFileSync(evidence,'utf8').trim().split(/\r?\n/).map(JSON.parse)){
    assert.equal(record.data.frames.length,3);
    assert.equal(record.data.scan.count,30);
  }
  assert.equal(run(process.execPath,[replay,evidence]).trim().split(/\r?\n/).length,4);
  console.log('Pulse, still, hard cut, loop and replay passed. Five samples missed the pulse.');
  const flash=join(dir,'single.mp4'),long=join(dir,'long.mp4');
  const isolated=Buffer.alloc(160*90*30,20);
  isolated.fill(220,160*90,2*160*90);
  run('ffmpeg',['-v','error','-f','rawvideo','-pix_fmt','gray','-s','160x90','-r','30','-i','-',
    '-c:v','libx264','-crf','0','-pix_fmt','yuv420p',flash],0,isolated);
  run('ffmpeg',['-v','error','-stream_loop','39','-i',files[3],'-c','copy',long]);
  const wide=join(dir,'extended.json');
  writeFileSync(wide,JSON.stringify({...JSON.parse(readFileSync(profile,'utf8')),duration_max:45,max_bytes:20000000}));
  const proof=join(dir,'extended.jsonl');
  const [a,b]=run(process.execPath,[source,'--jsonl','--scan-motion','--evidence',proof,wide,flash,long],2)
    .trim().split(/\r?\n/).map(JSON.parse);
  assert.equal(a.scan.active_steps,2);
  assert.equal(a.passed,false);
  assert.ok(a.findings.some(f=>f.code==='frame.isolated'));
  assert.equal(b.passed,true,JSON.stringify(b));
  assert.equal(b.scan.count,1200);
  run(process.execPath,[replay,proof]);
  console.log('Single flash rejected. A 1200-frame loop passes. Both decisions replay.');
} finally {
  rmSync(dir,{recursive:true,force:true});
}
