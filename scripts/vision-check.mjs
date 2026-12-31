// Four real release builds. Inputs are embedded in an isolated, disposable
// module so even targets without filesystem bindings see the same bytes.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { readFileSync, copyFileSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { deflateRawSync } from 'node:zlib';
import { cases } from './vision-cases.mjs';

const hash = raw => createHash('sha256').update(raw).digest('hex');
const field = process.argv.slice(2);
const second = field.length === 1 && field[0] === '--holdout';
assert.ok(!field.length || second || field.length === 2, 'Usage: node scripts/vision-check.mjs [--holdout | MEDIA_DIR PINNED_MANIFEST]');
const rows = second ? (await import('./vision-holdout.mjs')).cases()
  : field.length ? (await import('./vision-field.mjs')).recordings(...field) : cases();
if (second) {
  const lock = readFileSync(new URL('vision-holdout.lock.json',import.meta.url),'utf8').replaceAll('\r\n','\n');
  assert.equal(hash(lock),'c53425c3db9e815908f1005aae3b5b4fd49f885b11c3c265dd11f66f454ffc89');
  assert.deepEqual(rows.map(({id,raw,...labels})=>({id,frames:raw.length/14400,
    sha256:hash(raw),...labels})), JSON.parse(lock).records);
}
assert.equal(new Set(rows.map(r => r.id)).size, rows.length);
const driver = `
import {
  "MKcorl/framegate/tools/vision" @trial,
  "moonbitlang/core/compress/flate",
  "moonbitlang/core/encoding/base64",
  "moonbitlang/core/encoding/hex",
  "moonbitlang/core/crypto/sha256",
}
options("allow-experimental-packages": ["moonbitlang/core/compress/flate"])
pkgtype(kind: "executable")
`;
const main = `
fn emit(parts : Array[String]) -> Unit {
  let data = parts.join("")
  let compressed = try! @base64.decode(data)
  let raw = try! @flate.inflate_exact(compressed, max_output_bytes=12960000)
  let digest = @hex.encode(@sha256.sum256(raw))
  println(digest + " " + @trial.compare(raw).unwrap().stringify())
}
fn main {
${rows.map(({raw}) => {
  assert.ok(raw.length >= 43200 && raw.length <= 12960000 && raw.length % 14400 === 0);
  const parts = deflateRawSync(raw).toString('base64').match(/.{1,8192}/g);
  return '  emit([\n' + parts.map(p => JSON.stringify(p)).join(',\n') + '\n])';
}).join('\n')}
}
`;
function scores(results) {
  const summary = {};
  for (const axis of ['flicker','seam','motion']) {
    summary[axis] = {};
    for (const name of Object.keys(results[0][axis])) {
      const stats = {tp:0, tn:0, fp:0, fn:0, unknown:0, errors:[]};
      for (const [i,r] of rows.entries()) {
        const truth = r[axis], predicted = results[i][axis][name];
        assert.equal(typeof predicted, 'boolean');
        if (truth === null) { stats.unknown++; continue; }
        assert.equal(typeof truth, 'boolean');
        stats[(truth === predicted ? 't':'f') + (predicted ? 'p':'n')]++;
        if (truth !== predicted) stats.errors.push(r.id);
      }
      const negatives = stats.fp + stats.tn, positives = stats.tp + stats.fn;
      stats.false_positive_rate = negatives ? stats.fp/negatives : null;
      stats.false_negative_rate = positives ? stats.fn/positives : null;
      summary[axis][name] = stats;
    }
  }
  return summary;
}
const dir = mkdtempSync(join(tmpdir(), 'framegate-check-'));
const targets = ['native','js','wasm','wasm-gc'];
try {
  for (const pkg of ['.', 'vision', 'tools/vision']) {
    mkdirSync(join(dir,pkg),{recursive:true});
    for (const file of readdirSync(pkg)) {
      if (['moon.pkg','moon.mod'].includes(file) || (file.endsWith('.mbt') && !file.endsWith('test.mbt'))) {
        copyFileSync(join(pkg,file), join(dir,pkg,file));
      }
    }
  }
  mkdirSync(join(dir,'probe'));
  writeFileSync(join(dir,'probe','moon.pkg'),driver);
  writeFileSync(join(dir,'probe','main.mbt'),main);
  let reference;
  for (const target of targets) {
    const out = execFileSync('moon',['run','probe','--target',target,'--release','--deny-warn'],{
      cwd:dir, encoding:'utf8', windowsHide:true, maxBuffer: 8*1024*1024,
      stdio:['ignore','pipe','inherit']
    });
    const lines = out.split(/\r?\n/).filter(line => /^[0-9a-f]{64} \{/.test(line));
    assert.equal(lines.length, rows.length, target+' result count');
    const results = lines.map((line,i) => {
      assert.equal(line.slice(0,64), hash(rows[i].raw), rows[i].id);
      const result = JSON.parse(line.slice(65));
      assert.equal(result.vision.light.frames, rows[i].raw.length/14400);
      return result;
    });
    if (!reference) reference = results;
    for (const [i,result] of results.entries()) assert.deepEqual(result,reference[i],target+' '+rows[i].id);
    console.error(target, rows.length, 'verified');
  }
  const observations = rows.map(({id,raw,...expected},i) =>
    ({id,sha256:hash(raw),expected,result:reference[i]}));
  const digest = hash(JSON.stringify(observations));
  // Pin every signal and scalar, including false positives and misses.
  // FFmpeg version differences can change field pixels, so retain field
  // input hashes and compare the four targets on each host separately.
  if (second || !field.length) {
    const expected = second
      ? '2a8c34ad9c201e4d3f29c63a7216547f7bcca7a71c639c822acec16b3b69133e'
      : '89df1048176de6912954b5c4c6f917a5bc3bb166781a884b4bff3a14d2332674';
    assert.equal(digest,expected,'Frozen diagnostics changed');
  }
  console.log(JSON.stringify({targets,digest,scores:scores(reference),observations}));
} finally {
  rmSync(dir,{recursive:true,force:true,maxRetries:3});
}
