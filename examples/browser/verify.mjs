// Independent oracle for the bundled examples. No FrameGate imports.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const fixtures = [
  ['loop.mp4', 119, [], 'f07b559699c816f0b1a49df2232487f7869d4ecd6d35f6b8654cd2c7025a7283'],
  ['still.mp4', 1, ['frame.motion'], 'c97c5d65d256fffcf9ff3111ca3e87be96abbd78044fb5812f0ed17b39053c33'],
  ['cut.mp4', 120, ['frame.seam'], '4d1387f1fd6fb0a7107fbc64627765707f6661d4095ddeb374046e3fb6d2a1c7'],
];
const pixels = 160 * 90, frameBytes = 640 * 360 * 3 / 2;
const samples = Array.from({ length: 30 }, (_, i) => Math.floor(i * 3999 * 30 / (29 * 1000)));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const local = ['-protocol_whitelist', 'file,pipe', '-format_whitelist', 'mov'];

function decode(file, filter, format, size) {
  const raw = execFileSync('ffmpeg', ['-nostdin', '-v', 'error', '-xerror', '-threads:v', '1',
    ...local, '-i', file, '-map', '0:v:0', '-vf', filter, '-fps_mode', 'passthrough',
    '-pix_fmt', format, '-f', 'rawvideo', 'pipe:1'], { timeout: 40000, maxBuffer: 121 * size });
  assert.equal(raw.length, 120 * size, file + ' frame count in ' + format);
  return raw;
}

function frames(file) {
  const fields = 'codec_name,codec_type,width,height,pix_fmt,nb_frames,avg_frame_rate,duration,sample_aspect_ratio';
  const meta = JSON.parse(execFileSync('ffprobe', ['-v', 'error', ...local, '-show_entries',
    'stream=' + fields, '-of', 'json', file], { timeout: 30000, encoding: 'utf8' }));
  assert.deepEqual(meta.streams, [{ codec_type: 'video', codec_name: 'h264', width: 640, height: 360,
    pix_fmt: 'yuv420p', avg_frame_rate: '30/1', duration: '4.000000', nb_frames: '120',
    sample_aspect_ratio: '1:1' }], file + ' stream metadata or extra track');
  const raw = decode(file, 'null', 'yuv420p', frameBytes);
  return Array.from({ length: 120 }, (_, i) => sha(raw.subarray(i * frameBytes, (i + 1) * frameBytes)));
}

function distances(file) {
  const gray = decode(file, 'scale=160:90:flags=area,format=gray', 'gray', pixels);
  return Array.from({ length: 120 }, (_, i) => {
    let sum = 0;
    for (let j = 0; j < pixels; j++) sum += Math.abs(gray[j] - gray[i * pixels + j]);
    return sum;
  });
}

function findings(values) {
  const [peak, second] = [...values].sort((a, b) => b - a);
  const full = 255 * pixels, codes = [];
  if (peak * 20 < full) codes.push('frame.motion');
  else if (second * 20 < full) codes.push('frame.isolated');
  if (values.at(-1) * 200 > 3 * full) codes.push('frame.seam');
  return codes;
}

function verify(folder, bundled) {
  let total = 0, first, same = true;
  const manifest = [];
  for (const [name, unique, expected, pin] of fixtures) {
    const file = join(folder, name);
    const stat = lstatSync(file);
    assert.ok(stat.isFile() && stat.size > 0 && stat.size <= 180000, name + ' type or size');
    total += stat.size;
    const hash = sha(readFileSync(file));
    if (bundled) assert.equal(hash, pin, name + ' published SHA-256');
    same &&= hash === pin;
    manifest.push(hash + '  ' + name);
    const hashes = frames(file);
    first ??= hashes[0];
    assert.equal(hashes[0], first, name + ' first frame');
    assert.equal(new Set(hashes).size, unique, name + ' unique frames');
    assert.equal(hashes.at(-1) === first, name !== 'cut.mp4', name + ' endpoint');
    const sad = distances(file);
    assert.deepEqual(findings(sad), expected, name + ' all frames');
    assert.deepEqual(findings(samples.map(i => sad[i])), expected, name + ' 30 nominal samples');
    console.log(name, stat.size, unique, 'unique frames', expected.join(', ') || 'pass');
  }
  assert.ok(total <= 300 * 1024, 'sample set exceeds 300 KiB');
  const sums = readFileSync(join(folder, 'SHA256SUMS'), 'utf8').replace(/\r\n/g, '\n');
  assert.equal(sums.replace(/\n$/, ''), manifest.join('\n'), 'SHA-256 manifest');
  console.log('All 120 frames and 30 nominal samples verified.', total, 'bytes');
  console.log(same ? 'All three files match the published SHA-256 values.' :
    'The local encodings differ from the published files.');
}

if (process.argv.length > 3) throw Error('Usage: node verify.mjs [folder]');
const bundled = realpathSync(fileURLToPath(new URL('.', import.meta.url)));
const folder = process.argv[2] ? realpathSync(process.argv[2]) : bundled;
verify(folder, folder === bundled);
