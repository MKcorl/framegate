// node scripts/vision-bench.mjs BASELINE_EXE CURRENT_EXE [--rounds 12]
// node scripts/vision-bench.mjs --verify receipt.json
// Serial fresh-process wall times include ffprobe, FFmpeg, I/O and process startup.
// These are CLI costs. No language or isolated-kernel speedup follows from them.
import { spawnSync } from 'node:child_process';
import { accessSync, constants, existsSync, lstatSync, readFileSync, realpathSync, statSync } from 'node:fs';
import { availableParallelism, cpus, release, totalmem } from 'node:os';
import { delimiter, isAbsolute, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual as equal } from 'node:util';
import { parse, rows, sha256 } from './native-utils.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const folder = join(root, 'examples', 'browser');
const schema = 'framegate.vision-bench.v1', seed = 20261231;
const pins = {
  'profile.json': 'e226246f2c081a7db2319e503878eabc638066be8f212501a11199c52eebf1b6',
  'loop.mp4': 'f07b559699c816f0b1a49df2232487f7869d4ecd6d35f6b8654cd2c7025a7283',
  'still.mp4': 'c97c5d65d256fffcf9ff3111ca3e87be96abbd78044fb5812f0ed17b39053c33',
  'cut.mp4': '4d1387f1fd6fb0a7107fbc64627765707f6661d4095ddeb374046e3fb6d2a1c7',
};
const clips = ['loop.mp4', 'still.mp4', 'cut.mp4'];
const tasks = { help: [], loop: clips.slice(0, 1), batch: clips };
const flags = ['--jsonl', '--scan-motion', '--strict-decode'];
const arms = { A: 'baseline-strict', B: 'current-strict', V: 'current-inspect-vision' };
const programs = { A: 'baseline', B: 'current', V: 'current' };
const hashSource = url => sha256(readFileSync(url));
const sha = x => typeof x === 'string' && /^[0-9a-f]{64}$/.test(x);
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const positive = n => Number.isSafeInteger(n) && n > 0;
class Invalid extends Error {}
function need(ok, reason) { if (!ok) throw new Invalid(reason); }

// Every block of six uses every permutation once. Each successive pair
// reverses order within the workload. A partial block retains every trial.
function* schedule(rounds) {
  let state = seed;
  function draw(n) {
    state ^= state << 13; state ^= state >>> 17; state ^= state << 5;
    return (state >>> 0) % n;
  }
  function shuffle(list) {
    for (let i = list.length - 1; i > 0; i--) {
      const j = draw(i + 1);
      [list[i], list[j]] = [list[j], list[i]];
    }
    return list;
  }
  const plans = {};
  for (let round = 0; round <= rounds; round++) {
    const names = Object.keys(tasks);
    for (const task of round ? shuffle(names) : names) {
      if (round % 6 === 1) {
        plans[task] = shuffle(['ABV', 'AVB', 'BAV']).flatMap(s => {
          const reverse = [...s].reverse().join('');
          return draw(2) ? [s, reverse] : [reverse, s];
        });
      }
      const order = round ? plans[task][(round - 1) % 6] : 'ABV';
      for (const arm of order) if (task !== 'help' || arm !== 'V') yield { round, task, arm };
    }
  }
}

function fingerprint(exe) {
  const bytes = readFileSync(exe);
  return { bytes: bytes.length, sha256: sha256(bytes) };
}

function inputs() {
  for (const [name, digest] of Object.entries(pins)) {
    const path = join(folder, name);
    need(lstatSync(path).isFile() && fingerprint(path).sha256 === digest, 'fixture changed ' + name);
  }
}

function version(name, argument, required = true) {
  // Match the native CLI's absolute PATH search, including on Windows.
  for (const item of (process.env.PATH ?? '').split(delimiter)) {
    const dir = process.platform === 'win32' ? item.replace(/^"|"$/g, '') : item;
    if (!isAbsolute(dir)) continue;
    const path = join(dir, name + (process.platform === 'win32' ? '.exe' : ''));
    try {
      accessSync(path, constants.X_OK);
      if (!statSync(path).isFile()) continue;
    } catch { continue; }
    const proc = spawnSync(path, [argument], { encoding: 'utf8', timeout: 15000, windowsHide: true });
    const token = proc.status === 0 && proc.stdout.match(/^(?:\S+\s+(?:version\s+)?)?(v?\d[\w.+-]*)\b/);
    if (token) return token[1];
    break;
  }
  need(!required, name + ' unavailable');
  return null;
}

function environment() {
  const hardware = cpus();
  return {
    os: process.platform, release: release(), arch: process.arch, cpu: hardware[0]?.model ?? null,
    logical: hardware.length, available: availableParallelism(), ram_bytes: totalmem(),
    node: process.version, v8: process.versions.v8,
    ffmpeg: version('ffmpeg', '-version'), ffprobe: version('ffprobe', '-version'),
    moon_on_path: version('moon', 'version', false), moonc_on_path: version('moonc', '-v', false),
    peak_rss_bytes: null, memory_note: 'Node spawnSync does not expose portable child peak RSS',
  };
}

function validateOutput(job, bytes, reference) {
  const { task, arm } = job;
  const key = task + arm;
  let audit = null;
  if (task === 'help') {
    need(bytes.includes('--jsonl') && bytes.includes('--strict-decode'), 'help output');
  } else {
    if (arm === 'B' && !reference[task + 'A'].equals(bytes)) {
      const prior = reference[task + 'A'];
      let i = 0;
      while (i < prior.length && prior[i] === bytes[i]) i++;
      throw new Invalid('legacy stdout differs at byte ' + i);
    }
    const result = rows(bytes);
    need(result.length === tasks[task].length, 'record count');
    const baseline = arm === 'V' ? rows(reference[task + 'A']) : result;
    for (const [i, entry] of result.entries()) {
      const expected = baseline[i], name = tasks[task][i];
      if (arm === 'V') {
        need(object(entry) && !('error' in entry) && object(entry.vision) && Object.keys(entry.vision).length,
          name + ' missing vision');
        if (!equal(entry.audit, expected)) {
          const field = ['profile', 'file', 'passed', 'findings', 'motion_delta', 'seam_delta', 'scan']
            .find(k => !equal(expected[k], entry.audit?.[k]));
          throw new Invalid(name + ' audit differs in ' + (field || 'record shape'));
        }
        if ('passed' in entry) need(entry.passed === expected.passed, name + ' decision drift');
      }
      need(expected.file === name && expected.profile === 'sundial-bay-4s' && expected.scan?.count === 120 &&
        expected.passed === (i === 0) && equal(expected.findings.filter(f => f.level === 'error').map(f => f.code),
          [[], ['frame.motion'], ['frame.seam']][i]), name + ' unexpected fixture result');
    }
    const decisions = arm === 'V' ? result.map(r => r.audit) : result;
    audit = sha256(JSON.stringify(decisions, (_, v) => object(v) ?
      Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v));
  }
  reference[key] ??= bytes;
  need(reference[key].equals(bytes), 'output changed across invocations');
  return audit;
}

function measure(job, paths, reference) {
  const { task, arm } = job;
  const args = task === 'help' ? ['--help'] :
    [...(arm === 'V' ? ['--inspect-vision'] : flags), join(folder, 'profile.json'),
      ...tasks[task].map(f => join(folder, f))];
  const exe = paths[programs[arm]];
  const options = { cwd: root, windowsHide: true, timeout: 120000, maxBuffer: 16 << 20,
    stdio: ['ignore', 'pipe', 'pipe'] };
  const start = process.hrtime.bigint();
  const p = spawnSync(exe, args, options);
  const ns = Number(process.hrtime.bigint() - start);
  need(!p.error && !p.signal && p.status === (task === 'batch' ? 2 : 0), 'unexpected exit ' + p.status);
  need(p.stderr.length === 0, 'unexpected stderr');
  const audit_sha256 = validateOutput(job, p.stdout, reference);
  return { ...job, ns, exit: p.status, stdout_sha256: sha256(p.stdout), audit_sha256 };
}

function stats(values) {
  const xs = values.sort((a, b) => a - b), n = xs.length;
  return { p50: (xs[(n - 1) >> 1] + xs[n >> 1]) / 2, p95: xs[n - 1 - Math.floor(n / 20)] };
}

function summarize(report) {
  const { rounds, trials } = report;
  need(report.schema === schema && report.seed === seed && positive(rounds) && equal(report.inputs, pins) &&
    equal(report.arms, arms) && Array.isArray(trials) && trials.length === 8 * (rounds + 1), 'receipt shape');
  const { baseline, current } = report.builds;
  need([baseline, current].every(b => positive(b.bytes) && sha(b.sha256)) &&
    baseline.sha256 !== current.sha256 && sha(report.runner_sha256) && sha(report.parser_sha256),
    'binary or harness inventory');
  const expected = {}, audits = {}, summary = {};
  let index = 0;
  for (const { round, task, arm } of schedule(rounds)) {
    const row = trials[index++];
    need(row.round === round && row.task === task && row.arm === arm && positive(row.ns) &&
      row.exit === (task === 'batch' ? 2 : 0) && sha(row.stdout_sha256), 'invalid trial ' + index);
    const id = task + (arm === 'B' && task !== 'help' ? 'A' : arm);
    expected[id] ??= row.stdout_sha256;
    need(expected[id] === row.stdout_sha256, 'inconsistent output hash');
    audits[task] ??= row.audit_sha256;
    need(task === 'help' ? row.audit_sha256 === null :
      sha(row.audit_sha256) && row.audit_sha256 === audits[task], 'inconsistent audit hash');
  }
  for (const [task, files] of Object.entries(tasks)) {
    const durations = {}, byArm = {};
    for (const arm of task === 'help' ? 'AB' : 'ABV') {
      const ns = trials.filter(r => r.round > 0 && r.task === task && r.arm === arm).map(r => r.ns);
      durations[arm] = ns;
      byArm[arm] = { ms: stats(ns.map(t => t / 1e6)) };
      if (files.length) byArm[arm].files_s = stats(ns.map(t => files.length * 1e9 / t));
    }
    const ratio = (x, y) => stats(durations[x].map((t, i) => t / durations[y][i]));
    const paired_time_ratio = { current_over_baseline: ratio('B', 'A') };
    if (files.length) paired_time_ratio.vision_over_current = ratio('V', 'B');
    summary[task] = { byArm, paired_time_ratio };
  }
  return summary;
}

let active = null;
try {
  const argv = process.argv.slice(2);
  if (argv.length === 2 && argv[0] === '--verify') {
    const raw = readFileSync(argv[1]);
    const data = parse(new TextDecoder(raw[0] === 255 && raw[1] === 254 ? 'utf-16le' : 'utf-8',
      { fatal: true }).decode(raw));
    need(equal(summarize(data), data.summary), 'summary mismatch');
    console.log(JSON.stringify({ verified: true, trials: data.trials.length, summary: data.summary }, null, 2));
  } else {
    const rounds = argv.length === 2 ? 12 : Number(argv[3]);
    need((argv.length === 2 || (argv.length === 4 && argv[2] === '--rounds' && /^[1-9]\d*$/.test(argv[3]))) &&
      positive(rounds), 'usage: node scripts/vision-bench.mjs BASELINE_EXE CURRENT_EXE [--rounds N]');
    const exe = p => realpathSync.native(process.platform === 'win32' && !existsSync(p) ? p + '.exe' : p);
    const paths = { baseline: exe(argv[0]), current: exe(argv[1]) };
    const builds = () => ({ baseline: fingerprint(paths.baseline), current: fingerprint(paths.current) });
    inputs();
    const report = {
      schema, seed, rounds, arms, inputs: pins, builds: builds(), environment: environment(),
      runner_sha256: hashSource(new URL(import.meta.url)),
      parser_sha256: hashSource(new URL('./native-utils.mjs', import.meta.url)),
      timer: 'spawnSync wall ns including startup, ffprobe and FFmpeg. Round 0 preflight excluded.',
      trials: [],
    };
    need(report.builds.baseline.sha256 !== report.builds.current.sha256, 'identical binaries');
    const reference = {};
    for (const job of schedule(rounds)) {
      active = job;
      report.trials.push(measure(job, paths, reference));
    }
    active = null;
    inputs();
    need(equal(builds(), report.builds), 'changed executable');
    report.summary = summarize(report);
    console.log(JSON.stringify(report, null, 2));
  }
} catch (error) {
  console.log(JSON.stringify({ ok: false, active, reason: error instanceof Invalid ? error.message :
    'check tool availability, executable paths and valid JSONL' }));
  process.exitCode = 1;
}
