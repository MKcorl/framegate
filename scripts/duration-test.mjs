import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const dir = mkdtempSync(join(tmpdir(), 'framegate-duration-'));
const script = name => fileURLToPath(new URL('./'+name+'.mjs', import.meta.url));
function run(bin, args, status=0) {
  const result = spawnSync(bin, args, {encoding:'utf8', timeout:30000});
  assert.equal(result.status, status, String(result.error ?? result.stderr)+result.stdout);
  return result.stdout;
}
const records = text => text.trim().split(/\r?\n/).map(JSON.parse);

try {
  const profile = join(dir, 'delivery.json');
  const evidence = join(dir, 'evidence.jsonl');
  writeFileSync(profile, JSON.stringify({
    name:'picture-duration', width:160, height:90, fps:30,
    duration_min:0.99, duration_max:1.1, max_bytes:1000000,
    video_codec:'h264', pixel_format:'yuv420p', audio_policy:'require',
    motion_min:0, seam_max:0
  }));
  const files = [];
  for (const ext of ['mp4','mkv']) {
    for (const seconds of [1,0.2]) {
      const file = join(dir, 'picture-'+seconds+'.'+ext);
      // Audio first ensures packet selection uses the actual video stream index.
      run('ffmpeg', ['-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo:d=1',
        '-f','lavfi','-i','testsrc2=s=160x90:r=30:d='+seconds,
        '-map','0:a','-map','1:v','-c:a','aac','-c:v','libx264','-pix_fmt','yuv420p',file]);
      files.push(file);
    }
  }
  const expected = [true,false,true,false];
  for (const flags of [[],['--strict-decode','--evidence',evidence]]) {
    const output = run(process.execPath, [script('preflight'),'--jsonl',...flags,profile,...files], 2);
    const reports = records(output);
    assert.deepEqual(reports.map(r=>r.passed), expected, output);
    for (const report of reports) {
      const errors = report.findings.filter(f=>f.level==='error').map(f=>f.code);
      assert.deepEqual(errors, report.passed ? [] : ['video.duration']);
    }
  }
  for (const {data,report} of records(readFileSync(evidence,'utf8'))) {
    const [audio,video] = data.probe.streams;
    assert.equal(audio.duration, undefined);
    assert.ok(Math.abs(Number(video.duration)-(report.passed ? 1 : 0.2)) < 0.002);
  }
  const replay = records(run(process.execPath, [script('replay'),evidence]));
  assert.deepEqual(replay.map(r=>r.passed), expected);
  console.log('MP4 and MKV picture duration checks passed in both modes and offline replay.');
} finally {
  rmSync(dir,{recursive:true,force:true});
}
