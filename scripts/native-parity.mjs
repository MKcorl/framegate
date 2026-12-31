// After building the JS core, compare both real collectors and all four replay paths.
import {readFileSync, writeFileSync} from 'node:fs';
import {basename, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {check, rows, run, same, withFixture} from './native-utils.mjs';

function fixtures(root) {
  const file = name => join(root, name);
  function encode(args, input) {
    run(['ffmpeg', '-nostdin', '-v', 'error', ...args], {input, timeout:90000});
  }

  // A pulse between quick samples 0 and 7. Intra frames give an exact packet cut.
  const pulse = file("片 100% & '$(echo test)'.mp4"), short = file('11-of-30.mp4');
  const gray = Buffer.alloc(30 * 14400, 20);
  gray.fill(200, 14400, 7 * 14400);
  encode(['-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '160x90', '-r', '30', '-i', '-',
          '-c:v', 'libx264', '-crf', '0', '-g', '1', '-pix_fmt', 'yuv420p',
          '-movflags', '+faststart', pulse], gray);
  const probe = run(['ffprobe', '-v', 'error', '-show_entries', 'packet=pos',
                     '-of', 'json', pulse], {timeout:30000});
  const {packets} = JSON.parse(probe.stdout);
  const cutAt = Number(packets[11].pos), data = readFileSync(pulse);
  check(packets.length === 30 && Number.isSafeInteger(cutAt) && cutAt > 0 && cutAt < data.length,
        'expected 30 packets and a valid boundary');
  writeFileSync(short, data.subarray(0, cutAt));

  const rotated = file('rotate.mp4'), cover = file('cover.mp4'), art = file('art.jpg');
  const opts = run(['ffmpeg', '-hide_banner', '-h', 'full'], {timeout:30000});
  if (opts.stdout.includes('-display_rotation')) {
    encode(['-display_rotation', '90', '-i', pulse, '-c', 'copy', rotated]);
  } else {
    encode(['-i', pulse, '-c', 'copy', '-metadata:s:v:0', 'rotate=90', rotated]);
  }
  encode(['-i', pulse, '-frames:v', '1', '-c:v', 'mjpeg', art]);
  encode(['-i', pulse, '-i', art, '-map', '0:v', '-map', '1:v', '-c', 'copy',
          '-disposition:v:1', 'attached_pic', cover]);
  const source = file('source.mp4'), cut = file('edit.mp4');
  encode(['-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=30:d=3', '-c:v', 'libx264',
          '-g', '90', '-bf', '0', source]);
  encode(['-ss', '0.5', '-i', source, '-t', '1', '-c', 'copy', cut]);
  // Put audio first and let its full second hide a 0.2-second picture.
  for (const ext of ['mp4', 'mkv']) {
    encode(['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo:d=1', '-t', '0.2',
            '-i', pulse, '-map', '0:a', '-map', '1:v', '-c:a', 'aac',
            '-c:v', 'copy', file('masked.'+ext)]);
  }
  return {pulse, short, rotated, cover, cut};
}

function compare(exe, root) {
  const {pulse, short, rotated, cover, cut} = fixtures(root);
  const profile = join(root, '交付 specs.json'), loop = join(root, 'loop.json'), bad = join(root, 'bad.json');
  const spec = {name:'parity', width:160, height:90, fps:30, duration_min:0.99,
                duration_max:1.1, max_bytes:1000000, video_codec:'h264',
                pixel_format:'yuv420p', audio_policy:'allow', motion_min:0, seam_max:0};
  writeFileSync(profile, JSON.stringify(spec));
  writeFileSync(loop, JSON.stringify({...spec, motion_min:0.05, seam_max:0.015}));
  writeFileSync(bad, '{"name":"duplicate",'+JSON.stringify(spec).slice(1));
  const node = script => [process.execPath, fileURLToPath(new URL(script, import.meta.url))];
  const writers = [[...node('preflight.mjs'), '--jsonl'], [exe, '--jsonl']];
  const readers = [node('replay.mjs'), [exe, '--replay']];
  function invoke(args, code=0) {
    const p = run(args, {code, cwd:root, timeout:90000});
    if (code === 1) check(!p.stdout.length && p.stderr.length, 'invalid CLI error channel');
    return rows(p.stdout);
  }
  for (const writer of writers) {
    for (const args of [[], ['--unknown', profile, pulse], [bad, pulse], ['unknown', pulse]]) {
      invoke([...writer, ...args], 1);
    }
  }

  function batch(name, options, cases) {
    const files = cases.map(([path]) => path);
    const results = [];
    for (const [i, writer] of writers.entries()) {
      const proof = join(root, name+'-'+i+'.jsonl');
      const args = [...writer, '--evidence', proof, ...options, ...files];
      const reports = invoke(args, cases.every(([,code]) => code === null) ? 0 : 2);
      same(reports.map(r => r.file), files.map(p => basename(p)), name+' input order');
      const expected = [];
      for (const [j, report] of reports.entries()) {
        const code = cases[j][1];
        const errors = report.findings.filter(f => f.level === 'error').map(f => f.code);
        check(report.passed === (code === null) && (code === null ? errors.length === 0 :
              code.split('|').some(c => errors.includes(c))), name+' decision '+(j+1));
        if (errors.includes('collector.error')) {
          // OS diagnostics may differ. A failed collection has no evidence.
          for (const f of report.findings) if (f.code === 'collector.error') delete f.detail;
        } else {
          expected.push({index:j+1, verified:true, passed:report.passed});
        }
      }

      const data = readFileSync(proof);
      check(files.every(f => !data.includes(basename(f))), name+' filename in evidence');
      const records = rows(data);
      for (const reader of readers) {
        same(invoke([...reader, proof]), expected, name+' reader disagreement');
      }
      invoke(args, 1);
      same(readFileSync(proof), data, name+' overwritten proof');
      writeFileSync(proof, JSON.stringify({...records[0], digest:'0'.repeat(64)})+'\n');
      same(invoke([...readers[1-i], proof], 2), [], 'tampered record emitted a receipt');
      // Key order affects checksums. Both readers have already verified every original.
      for (const record of records) delete record.digest;
      results.push({reports, records});
    }
    same(results[0], results[1], name+' JS/native mismatch');
    console.log(name+': '+files.length+' reports and cross-replay matched');
  }

  batch('metadata', [profile], [[pulse,null], [cover,null], [cut,null]]);
  batch('strict', ['--strict-decode', profile], [
    [cut,null], [join(root, 'missing.mp4'),'collector.error'], [rotated,'video.rotation'],
    [join(root, 'masked.mp4'),'video.duration'], [join(root, 'masked.mkv'),'video.duration|video.packet_duration'],
    [short,'video.frame_count|collector.error']
  ]);
  batch('sample', [loop], [[pulse,'frame.motion']]);
  batch('scan', ['--scan-motion', '--strict-decode', loop], [[pulse,null]]);
  batch('preset', ['kv-loop-1080p'], [[pulse,'format.duration']]);
}

withFixture('parity', compare);
