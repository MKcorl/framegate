// Black-box native inspection. Run with Node 22.3+, FFmpeg and ffprobe on PATH.
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {basename, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {check, rows, run, same, withFixture} from './native-utils.mjs';

const samples = fileURLToPath(new URL('../examples/browser/', import.meta.url));
const profile = join(samples, 'profile.json');

function verify(exe, root) {
  const file = name => join(root, name);
  const cli = (args, code) => rows(run([exe, ...args], {cwd:root, code}).stdout);
  const original = (spec, inputs, code) =>
    cli(['--jsonl', '--scan-motion', '--strict-decode', spec, ...inputs], code);

  function inspect(spec, inputs, actions) {
    const code = actions.every(a => a === 'allow') ? 0 : 2;
    const data = cli(['--inspect-vision', spec, ...inputs], code);
    same(data.map(r => r.action), actions, 'vision decisions or order');
    for (const r of data) {
      check(r.schema === 'framegate.vision.v1' && r.strict === true && r.replayable === false &&
            r.file === basename(r.file) && r.passed === (r.action === 'allow'), 'vision envelope');
      if (r.action === 'unassessed') {
        same(r.review_reasons, null, 'unavailable media cannot be cleared for review');
        check(r.vision === null && typeof r.error === 'string' && r.error.length &&
              !r.error.includes(basename(root)), 'missing or private media error');
        continue;
      }
      check(r.passed === r.audit.passed && r.file === r.audit.file && !('error' in r), 'audit disagreement');
      check(Array.isArray(r.review_reasons), 'missing review list');
      const {light, shape, motion} = r.vision;
      check(light.frames === motion.frames && motion.steps === motion.frames-1 &&
            shape.steps === Math.min(motion.steps, 6) &&
            typeof motion.sustained_local_motion === 'boolean' &&
            typeof shape.suspect === 'boolean' && Number.isFinite(light.peak_residual), 'vision fields');
      if (r.audit.scan) same(light.frames, r.audit.scan.count, 'inconsistent frame count');
    }
    return data;
  }

  const examples = inspect(profile, [samples], ['reject','allow','reject']);
  same(examples.map(r => r.file), ['cut.mp4','loop.mp4','still.mp4'], 'directory order');
  same(examples.map(r => r.audit), original(profile, [samples], 2), 'changed strict audit');
  const [cut, loop, still] = examples;
  check(cut.vision.shape.suspect && !loop.vision.shape.suspect &&
        loop.vision.motion.sustained_local_motion && !still.vision.motion.sustained_local_motion,
        'cut, loop or still diagnostics');
  const spec = JSON.parse(readFileSync(profile, 'utf8'));
  const off = file('metadata.json'), cutFile = join(samples, 'cut.mp4');
  writeFileSync(off, JSON.stringify({...spec, motion_min:0, seam_max:0}));
  const [advisory] = inspect(off, [cutFile], ['allow']);
  same(advisory.audit, original(off, [cutFile], 0)[0], 'disabled visual rules');
  same(advisory.vision, cut.vision, 'diagnostic depends on profile');
  same(advisory.review_reasons, [], 'disabled checks raised concerns');

  // The native MPEG-4 encoder avoids any dependency on an external codec library.
  const custom = file('clips.json');
  writeFileSync(custom, JSON.stringify({...spec, width:160, height:90, video_codec:'mpeg4',
    duration_min:0.05, duration_max:31, max_bytes:2000000}));
  function encode(name, source, input) {
    const path = file(name);
    run(['ffmpeg', '-nostdin', '-v', 'error', '-n', ...source, '-c:v', 'mpeg4', '-g', '1',
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', path], {input});
    return path;
  }
  const limits = [2,3,900,901].map(n => encode(n+'.mp4',
    ['-f','lavfi','-i','color=black:s=160x90:r=30','-frames:v',String(n)]));
  const pulse = Buffer.alloc(4*14400, 20);
  pulse.fill(220, 14400, 28800);
  const flash = encode('pulse.mp4', ['-f','rawvideo','-s','160x90','-pix_fmt','gray','-r','30','-i','-'], pulse);
  const boundaries = inspect(custom, [...limits, flash],
    ['unassessed','reject','reject','unassessed','reject']);
  same(boundaries.map(r => r.vision?.light.frames), [undefined,3,900,undefined,4], 'frame limits');
  same(boundaries[4].vision.light.flicker_reversals, 1, 'one light reversal');
  same(boundaries[4].vision.light.cyclic_exposure_pulses, 1, 'one closed pulse');
  const prior = original(custom, [limits[1], limits[2], limits[3], flash], 2);
  same([boundaries[1].audit, boundaries[2].audit, boundaries[4].audit],
       [prior[0], prior[1], prior[3]], 'changed full scans');
  same(prior[2].scan.count, 901, 'vision cap leaked into existing CLI');

  // The legacy motion rule can admit two bright frames and miss small,
  // sustained translation. Preserve decisions while exposing the conflict.
  function control(name, paint) {
    const data = Buffer.alloc(12*14400, 40);
    for (let t=0; t<12; t++) paint(data.subarray(14400*t, 14400*(t+1)), t);
    return encode(name+'.mp4',
      ['-f','rawvideo','-s','160x90','-pix_fmt','gray','-r','30','-i','-'], data);
  }
  const controls = [
    control('double-light', (frame,t) => { if (t===4 || t===5) frame.fill(96); }),
    control('translate', (frame,t) => {
      const left = 36 + Math.min(t,11-t);
      for(let y=24; y<36; y++) frame.fill(190,y*160+left,y*160+left+12);
    }),
    control('tile-cut', (frame,t) => {
      if(t>=6) for(let y=15; y<25; y++) frame.fill(190,y*160+8,y*160+18);
    }),
  ];
  const checked = inspect(custom, controls, ['allow','reject','reject']);
  same(checked.map(r=>r.review_reasons),
    [['possible_light_only'],['subthreshold_translation'],['local_seam']], 'review hints');
  same(checked.map(r=>r.audit),original(custom, controls, 2),'review changed contract');
  same(inspect(off, controls, ['reject','reject','reject']).map(r=>r.review_reasons),
    [[],[],[]],'disabled signals raised concerns');

  // Early EOF can be a decoder failure or a successful decode of a truncated track.
  const {packets} = JSON.parse(run(['ffprobe','-v','error','-show_entries','packet=pos',
                                    '-of','json',limits[2]]).stdout);
  const raw = readFileSync(limits[2]), end = Number(packets[11].pos);
  check(Number.isSafeInteger(end) && end > 0 && end < raw.length, 'invalid packet position');
  const truncated = file('short.mp4'), corrupt = file('broken.mp4'), list = file('list.txt');
  writeFileSync(truncated, raw.subarray(0,end));
  writeFileSync(corrupt, 'not a video');
  writeFileSync(list, "ffconcat version 1.0\nfile '3.mp4'\n");
  mkdirSync(file('empty'));
  const failed = inspect(profile, [truncated, corrupt, list, file('missing.mp4'), file('empty'), join(samples,'loop.mp4')],
    [...Array(5).fill('unassessed'), 'allow']);
  if (failed[0].audit) check(failed[0].audit.findings.some(f => f.code === 'video.frame_count'), 'truncated audit');
  check(failed.slice(1,5).every(r => r.audit === null), 'unavailable media has an audit');
  same(failed[5], loop, 'failed input poisoned next file');
  same(cli(['--inspect-vision', profile, '--quick', samples], 1), [], 'allowed incompatible flags');
  const report = file('vision.jsonl');
  writeFileSync(report, JSON.stringify(loop)+'\n');
  same(cli(['--replay', report], 2), [], 'accepted vision as evidence');
  same(cli(['--summarize-guard', report], 1), [], 'accepted vision as guard records');
  console.log('Native vision passed: strict audit parity, diagnostic fields, 2/3/900/901 frames, media errors and replay isolation.');
}

withFixture('vision', verify);
