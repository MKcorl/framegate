import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const cwd = fileURLToPath(new URL('../', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'framegate-mp4-'));
const file = name => join(dir, name);
function run(bin, args, code) {
  const r = spawnSync(bin, args, { cwd, encoding: 'utf8', timeout: 120000 });
  if (r.error) throw r.error;
  assert.equal(r.status, code, r.stderr);
  return r.stdout;
}
function check(code, inputs, reasons) {
  const out = run('moon', ['run', 'tools/mp4/cli', '--target', 'native',
    '--release', '--deny-warn', '--', ...inputs.map(file)], code);
  const rows = out.trim() ? out.trim().split(/\r?\n/).map(JSON.parse) : [];
  assert.deepEqual(rows, reasons.map((reason, i) => ({
    index: i + 1, accepted: reason === 'accepted', reason,
  })));
}

try {
  const source = join(cwd, 'examples/browser/loop.mp4');
  copyFileSync(source, file('valid clip.MP4'));
  run('ffmpeg', ['-nostdin', '-v', 'error', '-n', '-i', source, '-map', '0:v:0',
    '-an', '-c:v', 'copy', '-f', 'mov', file('real.mov')], 0);
  copyFileSync(file('real.mov'), file('renamed.mp4'));
  writeFileSync(file('short.mp4'), 'ftyp');
  writeFileSync(file('bad.mp4'), Buffer.alloc(16));
  // A plausible ftyp box alone cannot pass the FFprobe check.
  writeFileSync(file('truncated.mp4'), Buffer.from('000000106674797069736f6d00000000', 'hex'));
  check(1, [], []);
  check(0, ['valid clip.MP4'], ['accepted']);
  check(2, ['real.mov', 'renamed.mp4', 'valid clip.MP4', 'bad.mp4', 'short.mp4'],
    ['suffix', 'brand', 'accepted', 'ftyp', 'short']);
  check(1, ['short.mp4', 'truncated.mp4', 'valid clip.MP4', 'missing.mp4', 'real.mov'],
    ['short', 'measurement_failed', 'accepted', 'measurement_failed', 'suffix']);
  console.log('MP4 CLI: 4/4 batches passed.');
} finally {
  rmSync(dir, { recursive: true, force: true });
}
