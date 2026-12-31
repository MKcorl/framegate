// Render Sundial Bay with MoonBit, then encode the three fixtures with libx264.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const rgbSize = 640 * 360 * 3;
const sha = bytes => createHash('sha256').update(bytes).digest('hex');

function render() {
  const env = { ...process.env };
  if (process.platform === 'win32' && process.env.MOON_CC === undefined) env.MOON_CC = 'cl.exe';
  const build = execFileSync('moon', ['build', 'tools/samples/cli', '--target', 'native',
    '--release', '--deny-warn', '--output-json'], { cwd: root, env, encoding: 'utf8', timeout: 240000 });
  const artifacts = build.split(/\r?\n/).flatMap(line => {
    try { return [JSON.parse(line)]; } catch { return []; }
  })
    .filter(a => a?.$message_type === 'artifact' && a.target_backend === 'native' &&
      a.package === 'MKcorl/framegate/tools/samples/cli');
  assert.equal(artifacts.length, 1);
  const rgb = execFileSync(resolve(root, artifacts[0].path), [], { maxBuffer: rgbSize * 121, timeout: 60000 });
  assert.equal(rgb.length, rgbSize * 120);
  assert.ok(rgb.subarray(0, rgbSize).equals(rgb.subarray(-rgbSize)));
  assert.equal(sha(rgb), '963b434153aae54f6281a4b07b59bc5698c53f1834a4d17ec3f2b7401dea320b');
  return rgb;
}

const color = ['-color_range', 'tv', '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709'];
const scale = 'scale=out_color_matrix=bt709:out_range=tv:flags=bilinear+accurate_rnd+bitexact,format=yuv420p';
const source = yuv => [...(yuv ? color : []), '-f', 'rawvideo', '-pix_fmt', yuv ? 'yuv420p' : 'rgb24',
  '-framerate', '30', '-s', yuv ? '640x368' : '640x360', '-i', 'pipe:0', '-map', '0:v', '-an', '-map_metadata', '-1'];
const ff = (args, input) => execFileSync('ffmpeg', ['-hide_banner', '-v', 'error', '-n', ...args],
  { input, timeout: 120000, maxBuffer: 1048576 });

function encode(path, frames, still = false) {
  let params = 'keyint=119:min-keyint=119:scenecut=0:ipratio=1:pbratio=1:aq-mode=0:deblock=-3,-3';
  if (still) params += ':bframes=0:weightp=0:ref=1:crop-rect=0,0,0,8';
  ff([...source(still), '-vf', still ? 'setsar=1/1' : scale + ',setsar=1/1', ...color,
    '-c:v', 'libx264', '-threads:v', '1', '-preset', 'slow', '-qp', '24', '-x264-params', params,
    '-fflags', '+bitexact', '-flags:v', '+bitexact', '-movflags', '+faststart', path], frames);
}

function generate(folder) {
  mkdirSync(dirname(folder), { recursive: true });
  mkdirSync(folder); // Never replace an existing directory or an original clip.
  const rgb = render();
  encode(join(folder, 'loop.mp4'), rgb);
  // H.264 codes 23 rows of 16 pixels. Re-padding a cropped reference can
  // change prediction at the bottom edge. Preserve all 368 decoded rows in
  // the predictor and signal the same eight-row crop to the player.
  const pad = 'pad=640:368:0:0,fillborders=bottom=8:mode=smear';
  const first = ff([...source(false), '-vf', scale + ',' + pad, '-f', 'rawvideo', 'pipe:1'],
    rgb.subarray(0, rgbSize));
  const seed = ff(['-apply_cropping', '0', '-i', join(folder, 'loop.mp4'),
    '-frames:v', '1', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1']);
  assert.equal(first.length, 640 * 368 * 3 / 2);
  assert.equal(seed.length, first.length);
  encode(join(folder, 'still.mp4'), Buffer.concat([first, ...Array(118).fill(seed), first]), true);
  // After the original 84 frames, play frames 24 through 59.
  rgb.copy(rgb, 84 * rgbSize, 24 * rgbSize, 60 * rgbSize);
  encode(join(folder, 'cut.mp4'), rgb);
  const lines = ['loop.mp4', 'still.mp4', 'cut.mp4'].map(name => {
    const bytes = readFileSync(join(folder, name)), hash = sha(bytes);
    console.log(name, bytes.length, hash);
    return hash + '  ' + name + '\n';
  });
  writeFileSync(join(folder, 'SHA256SUMS'), lines.join(''), { flag: 'wx' });
}

if (process.argv.length !== 3) throw Error('Usage: node generate.mjs NEW_DIRECTORY');
generate(resolve(process.argv[2]));
