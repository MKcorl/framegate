// D21 controls frozen in docs/vision-design.md. No labels for natural motion.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { closeSync, fstatSync, openSync, readFileSync, readSync } from 'node:fs';
import { join } from 'node:path';

const W = 160, H = 90, N = W * H, COUNT = 9;
const IDS = [
  122305394,122305395,122305397,122305402,122305403,124405261,132884888,
  132886811,132886820,132901914,132901915,132901916,132901918,142119384,
  142119385,144646776,144646777,144646778,144886402,43188669,43372966,
];
// git show 6517a5feee1d19ae74f0c0eced2df6831df0f4b3:bench/loops/manifest.json
const PIN = 'b427a8a69d101a35cdefb19d1a5c83ffb0a43f41a529fbd83a6b1276746b4fed';
const hash = bytes => createHash('sha256').update(bytes).digest('hex');

function firstNine(file, entry) {
  const fd = openSync(file, 'r');
  try {
    // Positional reads leave the same verified descriptor at byte zero for FFmpeg.
    const stat = fstatSync(fd);
    if (!stat.isFile() || stat.size !== entry.bytes) throw Error('Unexpected D21 input size');
    const bytes = Buffer.alloc(entry.bytes);
    for (let pos = 0; pos < bytes.length;) {
      const got = readSync(fd, bytes, pos, bytes.length - pos, pos);
      if (!got) throw Error('Truncated D21 input');
      pos += got;
    }
    if (hash(bytes) !== entry.sha256) throw Error('D21 input SHA-256 mismatch');
    // Hash the original container but disable audio on both sides of the demuxer.
    const raw = execFileSync('ffmpeg', [
      '-nostdin', '-v', 'error', '-xerror', '-threads', '1', '-filter_threads', '1',
      '-protocol_whitelist', 'pipe', '-f', 'matroska', '-an', '-sn', '-dn',
      '-discard:a', 'all', '-i', 'pipe:0', '-map', '0:v:0', '-an', '-sn', '-dn',
      '-frames:v', String(COUNT), '-vf', 'scale=160:90:flags=area,format=gray',
      // All 21 WebM streams use millisecond ticks. Avoid rounding VFR PTS to average fps.
      '-fps_mode', 'passthrough', '-enc_time_base', '1/1000', '-f', 'rawvideo', 'pipe:1',
    ], { stdio: [fd, 'pipe', 'pipe'], windowsHide: true, timeout: 60000 });
    if (raw.length !== COUNT * N) throw Error('Expected 9 gray 160x90 frames');
    return raw;
  } finally {
    closeSync(fd);
  }
}

// Filename-keyed byte stream. Reject 252..255 to sample all nine offsets evenly.
function* offsets(name) {
  for (let block = 0;; block++) {
    const seed = 'framegate-d21-noise-v1:' + name + ':' + block;
    for (const value of createHash('sha256').update(seed).digest()) {
      if (value < 252) yield (value % 9) - 4;
    }
  }
}

function controls(name, raw) {
  const image = raw.subarray(0, N);
  const repeat = () => Buffer.alloc(COUNT * N, image);
  const exposure = repeat(), noise = repeat(), back = repeat(), cut = repeat();
  const rng = offsets(name);
  for (let t = 0; t < COUNT; t++) {
    const base = t * N;
    if (t % 2) {
      for (let p = 0; p < N; p++) exposure[base + p] = Math.min(255, image[p] + 24);
    }
    for (let y = 33; y < 57; y++) {
      for (let x = 68; x < 92; x++) {
        const p = y * W + x;
        noise[base + p] = Math.max(0, Math.min(255, image[p] + rng.next().value));
      }
      if (t >= 4) {
        for (let x = 64; x < 96; x++) {
          const p = y * W + x;
          cut[base + p] = 255 - image[p];
        }
      }
    }
    // Move the sampling window right by 0,1,2,3,4,3,2,1,0; replicate the right edge.
    const shift = Math.min(t, COUNT - 1 - t);
    for (let y = 0; y < N; y += W) {
      for (let x = 0; x < W; x++) {
        back[base + y + x] = image[y + Math.min(W - 1, x + shift)];
      }
    }
  }
  const id = name.slice(0, -5);
  return [
    { id: id + '-original', raw, flicker: null, seam: null, motion: null },
    { id: id + '-exposure', raw: exposure, flicker: true, seam: false, motion: false },
    { id: id + '-noise', raw: noise, flicker: false, seam: false, motion: false },
    // The endpoint closes in position, with no velocity-continuity claim.
    { id: id + '-return', raw: back, flicker: false, seam: false, motion: true },
    { id: id + '-local-cut', raw: cut, flicker: false, seam: true, motion: false },
  ];
}

export function recordings(folder, manifestPath) {
  const text = readFileSync(manifestPath, 'utf8').replace(/^\uFEFF/, '').replaceAll('\r\n', '\n');
  if (hash(text) !== PIN) throw Error('Expected the archived D29 manifest at 6517a5f');
  const { sources } = JSON.parse(text);
  const names = IDS.map(id => 'c' + id + '.webm').sort();
  if (new Set(names).size !== 21) throw Error('Expected 21 distinct recordings');
  return names.flatMap(name => controls(name, firstNine(join(folder, name), sources[name])));
}
