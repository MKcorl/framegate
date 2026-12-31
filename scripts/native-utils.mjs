// Shared machinery for the three black-box native CLI tests. Node >=22.3.
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {basename, dirname, join} from 'node:path';
import {isDeepStrictEqual} from 'node:util';

export const sha256 = data => createHash('sha256').update(data).digest('hex');

export function check(ok, label) {
  if (!ok) throw new Error(label);
}

export function same(actual, expected, label) {
  check(isDeepStrictEqual(actual, expected), label);
}

export function sameFile(a, b) {
  const x = statSync(a, {bigint:true}), y = statSync(b, {bigint:true});
  return x.dev === y.dev && x.ino === y.ino;
}

export function run([program, ...args], {code=0, input, env, cwd, timeout=100000}={}) {
  const p = spawnSync(program, args, {
    cwd, env, input, timeout, windowsHide:true, maxBuffer:16 * 1024 * 1024,
    stdio:[input === undefined ? 'ignore' : 'pipe', 'pipe', 'pipe']
  });
  if (p.error) throw p.error;
  if (p.status !== code) {
    const error = new Error(basename(program)+' expected exit '+code+', got '+(p.signal || p.status));
    error.status = p.status;
    throw error;
  }
  return p;
}

// A plain JSON.parse silently keeps the last duplicate key. Count all colons
// outside strings and compare with the surviving object members at every depth.
export function parse(line) {
  let fields = 0;
  const value = JSON.parse(line, (_, v) => {
    if (typeof v === 'number') check(Number.isFinite(v), 'nonfinite JSON number');
    if (v && typeof v === 'object' && !Array.isArray(v)) fields += Object.keys(v).length;
    return v;
  });
  const syntax = line.replace(/"(?:[^"\\]|\\.)*"/g, '');
  check(fields === syntax.split(':').length-1, 'duplicate JSON field');
  return value;
}

export function rows(bytes) {
  if (bytes.length === 0) return [];
  const text = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
  const lines = text.split(/\r?\n/);
  if (lines.at(-1) === '') lines.pop();
  return lines.map(parse);
}

export const readRows = path => rows(readFileSync(path));

export function demoFolder(root) {
  const dirs = readdirSync(root).filter(s => s.startsWith('FrameGate-demo-'));
  check(dirs.length === 1, 'expected one fresh demo directory');
  return join(root, dirs[0]);
}

export function withFixture(name, test) {
  check(process.argv.length === 3, 'expected one native executable path');
  const exe = realpathSync.native(process.argv[2]);
  const parent = realpathSync.native(tmpdir());
  const root = mkdtempSync(join(parent, 'framegate-'+name+'-'));
  try {
    test(exe, root);
  } finally {
    check(dirname(root) === parent && realpathSync.native(root) === root, 'unexpected fixture path');
    rmSync(root, {recursive:true, force:true, maxRetries:3});
  }
}
