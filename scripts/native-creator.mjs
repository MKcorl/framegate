// Exercise a copied standalone binary with only FFmpeg tools or an empty tool PATH.
import {accessSync, constants, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync,
        realpathSync, statSync, symlinkSync, writeFileSync} from 'node:fs';
import {basename, delimiter, dirname, isAbsolute, join} from 'node:path';
import {check, demoFolder, readRows, rows, run, same, sameFile, sha256, withFixture} from './native-utils.mjs';

function tool(name) {
  const filename = process.platform === 'win32' ? name+'.exe' : name;
  for (const part of process.env.PATH.split(delimiter)) {
    const dir = part.replace(/^"|"$/g, '');
    if (!isAbsolute(dir)) continue;
    const path = join(dir, filename);
    try {
      accessSync(path, constants.X_OK);
      if (statSync(path).isFile()) return realpathSync.native(path);
    } catch (error) {
      if (!['ENOENT', 'ENOTDIR', 'EACCES'].includes(error.code)) throw error;
    }
  }
  throw new Error('Missing '+filename);
}

function isolatedPath(path) {
  // On Windows, Path and PATH are aliases for child-process lookup.
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => k.toUpperCase() !== 'PATH'));
  return {...env, PATH:path};
}

function guardSummary(cli, root, profile, demo, evidence) {
  const summary = join(root, 'guard.jsonl');
  const summarize = code => cli(['--summarize-guard', summary], code, true);
  for (const mode of ['--guard-seam', '--guard-motion']) {
    const clip = join(demo, 'loop.mp4');
    check(!cli([mode, 'vertical-ad-1080p', clip], 1).length, 'guard accepted disabled seam');
    const raw = cli([mode, profile, clip, join(demo, 'still.mp4')], 2);
    same(rows(raw).map(r => r.action), ['allow', 'reject'], mode+' decisions');
    const [passed, failed] = raw.toString().split(/\r?\n/);
    writeFileSync(summary, passed);
    const allow = rows(summarize(0));
    check(allow.length === 1 && allow[0].allow === 1, 'guard allow');
    writeFileSync(summary, passed+'\r\n'+failed);
    same(rows(summarize(2)), [{total:2, allow:1, review:0, reject:1, restored:0, errors:0, unassessed:0}],
         'guard offline summary');
    for (const bad of ['', Buffer.concat([raw, Buffer.from('\n')]), Buffer.concat([raw, Buffer.from('{')]),
                       Buffer.concat([raw, Buffer.from([255])]), '{"strict":true,'+passed.slice(1),
                       evidence, Buffer.alloc(12000001, 32)]) {
      writeFileSync(summary, bad);
      check(!summarize(1).length, mode+' invalid summary produced output');
    }
  }
}

function offlineReplay(cli, root, data) {
  const probe = join(root, 'offline.jsonl');
  const [one, two, three] = data.toString().split(/\r?\n/);
  writeFileSync(probe, [one, two, three].join('\r\n'));
  check(rows(cli(['--replay', probe], 0, true)).length === 3, 'CRLF replay');
  // Preserve original key order and sign the altered report to exercise recomputation.
  const boundary = one.lastIndexOf(',"digest":');
  check(boundary > 0, 'missing digest');
  const record = one.slice(0, boundary).replace('"passed":true', '"passed":false');
  const stale = record+',"digest":"'+sha256(record+'}')+'"}';
  check(JSON.parse(stale).report.passed === false, 'expected altered decision');
  for (const invalid of ['', one+'\n'+one, two+'\n'+one, three.slice(0,-2), Buffer.from([255]),
                         Buffer.alloc(12000001, 32), stale, '{"version":1,'+one.slice(1)]) {
    writeFileSync(probe, invalid);
    cli(['--replay', probe], 2, true);
  }
}

function scanLimits(cli, root, spec, loop, last) {
  const flash = join(root, 'flash.mp4'), profile = join(root, 'wide.json');
  const encode = args => run([tool('ffmpeg'), '-nostdin', '-v', 'error', ...args], {timeout:30000});
  encode(['-f', 'lavfi', '-i', "color=black:s=160x90:r=30:d=1,drawbox=color=white:t=fill:enable='eq(n,1)'",
          '-c:v', 'libx264', '-pix_fmt', 'yuv420p', flash]);
  writeFileSync(profile, JSON.stringify({...spec, duration_max:100, max_bytes:20000000}));
  const clips = [40, 80].map(count => {
    const path = join(root, count+'.mp4');
    encode(['-stream_loop', String(count-1), '-i', loop, '-c', 'copy', path]);
    return path;
  });
  const batch = rows(cli(['--jsonl', '--scan-motion', profile, flash, ...clips, last], 2));
  check(batch.length === 4, 'incomplete scan batch');
  const [a, b, c, d] = batch;
  check(!a.passed && a.findings.some(f => f.code === 'frame.isolated'), 'one-frame flash');
  check(b.passed && b.scan.count === 1200, '40 second loop');
  check(!c.passed && c.findings[0].code === 'collector.error' &&
        c.findings[0].detail.includes('33554432'), '32 MiB gray limit');
  check(d.passed, 'batch did not continue after overflow');
}

function inspect(exe, root) {
  const tools = join(root, 'tools'), binary = join(tools, basename(exe));
  mkdirSync(tools);
  copyFileSync(exe, binary);
  const dirs = new Set([dirname(tool('ffmpeg')), dirname(tool('ffprobe'))]);
  const online = isolatedPath([...dirs].join(delimiter)), offline = isolatedPath(tools);
  const cli = (args, code=0, noTools=false) =>
    run([binary, ...args], {code, cwd:root, env:noTools ? offline : online}).stdout;

  cli(['--help'], 0, true);
  cli(['--demo']);
  const demo = demoFolder(root), result = join(demo, 'output'), proof = join(result, 'evidence.jsonl');
  const loop = join(demo, 'loop.mp4'), profile = join(demo, 'demo.json');
  const spec = JSON.parse(readFileSync(profile)), evidence = readFileSync(proof);
  check(!readdirSync(demo, {recursive:true}).some(p => p.endsWith('inputs.local.jsonl')), 'private demo paths');
  same(readRows(join(result, 'results.jsonl')).map(r => r.passed), [true, false, false], 'demo decisions');
  const verified = rows(cli(['--replay', proof], 0, true));
  same(verified, [true, false, false].map((passed, i) => ({index:i+1, verified:true, passed})), 'offline replay');
  guardSummary(cli, root, profile, demo, evidence);
  cli(['kv-loop-1080p', loop], 2, true);
  const [unavailable] = rows(cli(['--jsonl', profile, loop], 2, true));
  check(!unavailable.passed && unavailable.findings[0].code === 'collector.error', 'missing FFmpeg');

  const src = join(root, 'files'), other = join(root, 'more'), empty = join(root, 'empty');
  for (const dir of [src, other, empty]) mkdirSync(dir);
  for (const name of ['z.mp4', 'a & 100%.mp4']) copyFileSync(loop, join(src, name));
  copyFileSync(join(demo, 'still.mp4'), join(other, 'z.mp4'));
  cli(['kv-loop-1080p', empty], 1);
  try {
    symlinkSync(join(other, 'z.mp4'), join(src, 'link.mp4'), 'file');
  } catch (error) {
    if (process.platform !== 'win32' || !['EPERM', 'EACCES'].includes(error.code)) throw error;
    console.warn('Optional link unavailable. The separate native-links test requires real links.');
  }

  const dest = join(root, 'new');
  cli(['--out', dest, '--manifest', '--evidence', proof, profile, src], 1);
  same(readFileSync(proof), evidence, 'existing evidence overwritten');
  check(!existsSync(dest), 'failed setup left an output tree');
  for (const path of [join(empty, 'missing', 'proof'), join(dest, 'report.txt')]) {
    cli(['--out', dest, '--evidence', path, profile, src], 1);
    check(!existsSync(dest), 'invalid evidence path left an output tree');
  }
  cli(['--manifest', profile, src], 1);
  // Legal profile, but too large for a record once evidence is included.
  const large = join(root, 'large.JSON');
  writeFileSync(large, JSON.stringify({...spec, comment:'q'.repeat(1989990)}));
  const args = ['--jsonl', '--scan-motion', large, loop];
  const direct = rows(cli(args));
  check(direct.length === 1 && direct[0].passed, 'large direct profile');
  const failures = rows(cli(['--evidence', join(root, 'large-proof'), ...args], 2));
  check(failures.length === 1, 'oversized record count');
  const [failed] = failures;
  check(failed.findings[0].code === 'collector.error', 'oversized record');

  const output = join(root, '中文 report');
  const params = ['--out', output, '--manifest', '--evidence', join(output, 'proof.jsonl'), profile, src, other];
  const text = cli(params, 2), report = join(output, 'report.txt');
  same(readFileSync(report), text, 'text summary');
  const results = readRows(join(output, 'results.jsonl'));
  same(results.map(r => r.file), ['a & 100%.mp4', 'z.mp4', 'z.mp4'], 'filename order');
  same(results.map(r => r.passed), [true, true, false], 'directory decisions');
  check(!existsSync(join(output, 'inputs.local.jsonl')), 'manifest inside output');
  check(!readdirSync(root, {recursive:true}).some(p => p.includes('.partial-')), 'partial file left behind');
  const manifest = readRows(output+'.inputs.local.jsonl');
  same(manifest.map(r => r.index), [1, 2, 3], 'manifest indices');
  check(sameFile(manifest[1].file, join(src, 'z.mp4')) &&
        sameFile(manifest[2].file, join(other, 'z.mp4')), 'same basename in two directories');
  cli(params, 1);
  same(readFileSync(report), text, 'existing report overwritten');
  cli(['--quick', '--scan-motion', profile, src], 1);
  cli(['--out', empty, '--jsonl', profile, src], 1);
  scanLimits(cli, root, spec, loop, join(src, 'z.mp4'));
  offlineReplay(cli, root, evidence);
  console.log('Demo, setup cleanup, private manifest, large contract, directory order, frame limits, offline replay and negative controls passed.');
}

withFixture('creator', inspect);
