// Strict discovery test. Missing symlink privileges are a failure, never a skip.
import {copyFileSync, existsSync, lstatSync, mkdirSync, readFileSync, readlinkSync,
        statSync, symlinkSync} from 'node:fs';
import {basename, dirname, join, relative, resolve} from 'node:path';
import {check, demoFolder, readRows, rows, run, same, sameFile, sha256, withFixture} from './native-utils.mjs';

const log = {platform:process.platform, status:'failed', stage:'setup'};

function windowsLink(path, directory) {
  // Inspect the actual reparse tag. A directory junction is not a symlink.
  // Match only the hex value so translated fsutil output works too.
  const system = join(process.env.SystemRoot, 'System32');
  const query = run([join(system, 'fsutil.exe'), 'reparsepoint', 'query', path]);
  const tag = query.stdout.toString('latin1').replaceAll('\0', '').match(/0x([a-f0-9]{8})/i);
  check(tag, 'missing_reparse_tag');
  log.reparse_tag = '0x'+tag[1].toUpperCase();
  check(log.reparse_tag === '0xA000000C', 'not_windows_symlink');

  // Read attributes of the link itself, including for dangling and cyclic links.
  const shell = join(system, 'WindowsPowerShell', 'v1.0', 'powershell.exe');
  const command = '$ErrorActionPreference="Stop"; [int][IO.File]::GetAttributes($env:FG_LINK)';
  const result = run([shell, '-NoProfile', '-NonInteractive', '-Command', command],
                     {env:{...process.env, FG_LINK:path}});
  const attrs = Number(result.stdout.toString().trim());
  check(Number.isInteger(attrs) && (attrs & 0x400) !== 0, 'not_reparse_point');
  check(Boolean(attrs & 0x10) === directory, 'link_kind');
}

function link(path, target, directory=false, live=true) {
  const rel = relative(dirname(path), target);
  symlinkSync(rel, path, directory ? 'dir' : 'file');
  check(lstatSync(path).isSymbolicLink(), 'not_symlink');
  if (process.platform === 'win32') windowsLink(path, directory);
  check(readlinkSync(path) === rel, 'readlink');
  if (!live) return;
  const info = statSync(path);
  check(sameFile(path, target) && info.isDirectory() === directory && info.isFile() !== directory,
        'target_kind');
  const child = directory ? 'loop.mp4' : '';
  same(readFileSync(join(path, child)), readFileSync(join(target, child)), 'target_read');
  const key = directory ? 'dir_links' : 'file_links';
  log[key] = (log[key] ?? 0) + 1;
}

function inspect(exe, root) {
  function cli(args, code=0) {
    const p = run([exe, ...args], {cwd:root, code, timeout:60000});
    log.last_cli_exit = p.status;
    return p;
  }
  log.binary_sha256 = sha256(readFileSync(exe));
  log.stage = 'demo';
  cli(['--demo']);
  const demo = demoFolder(root), profile = join(demo, 'demo.json');
  const mixed = join(root, '混合 videos'), only = join(root, '仅 链接');
  for (const folder of [mixed, only]) {
    mkdirSync(folder);
    log.stage = 'file_symlink';
    link(join(folder, '文件 别名.mp4'), join(demo, 'still.mp4'));
    log.stage = 'directory_symlink';
    link(join(folder, '目录 别名.MP4'), demo, true);
  }
  log.stage = 'broken_symlinks';
  const missing = join(mixed, '失效 链接.mov'), cyclic = join(mixed, '循环 链接.mp4');
  link(missing, join(root, 'absent.mp4'), false, false);
  link(cyclic, cyclic, false, false);
  check(!existsSync(missing), 'missing_target');
  check(resolve(mixed, readlinkSync(cyclic)) === cyclic, 'cyclic_target');
  log.dangling = log.self_link = true;

  log.stage = 'links_only';
  const dest = join(root, 'empty');
  const rejected = cli(['--out', dest, '--manifest', '--evidence', join(dest, 'proof.jsonl'), profile, only], 1);
  check(!rejected.stdout.length && rejected.stderr.includes('No supported videos in directory') &&
        !existsSync(dest) && !existsSync(dest+'.inputs.local.jsonl'), 'links_only_output');
  log.links_only_exit = rejected.status;

  log.stage = 'mixed';
  const real = join(mixed, '正常 视频.mp4');
  copyFileSync(join(demo, 'loop.mp4'), real);
  check(lstatSync(real).isFile(), 'control_kind');
  const output = join(root, '检查 结果'), proof = join(output, 'proof.jsonl');
  const report = cli(['--out', output, '--manifest', '--evidence', proof, profile, mixed]);
  same(report.stdout, readFileSync(join(output, 'report.txt')), 'summary');
  check(report.stdout.includes(basename(real)), 'summary_filename');
  const data = readFileSync(join(output, 'results.jsonl')), results = rows(data);
  check(results.length === 1 && results[0].file === basename(real) &&
        results[0].passed === true && results[0].scan.count === 30, 'results');
  same(rows(cli(['--jsonl', '--scan-motion', profile, mixed]).stdout), results, 'jsonl');
  log.regular_scanned = results.length;

  log.stage = 'manifest';
  const manifest = readRows(output+'.inputs.local.jsonl');
  same(manifest, [{index:1, file:real}], 'manifest');
  log.manifest_rows = manifest.length;
  log.stage = 'replay';
  const evidence = readFileSync(proof), records = rows(evidence);
  check(records.length === 1 && records[0].index === 1, 'evidence');
  same(records[0].data.scan, results[0].scan, 'evidence_scan');
  log.results_sha256 = sha256(data);
  log.evidence_sha256 = sha256(evidence);
  const replay = rows(cli(['--replay', proof]).stdout);
  same(replay, [{index:1, verified:true, passed:true}], 'replay');
  log.replayed = replay.length;
  log.stage = 'cleanup';
}

try {
  withFixture('links', inspect);
  log.status = 'passed';
  log.stage = 'complete';
} catch (error) {
  // Do not print private paths, manifests or command stderr.
  log.error = error.code ?? (/^[a-z_]+$/.test(error.message) ? error.message : error.name);
  if (Number.isInteger(error.errno)) log.errno = error.errno;
  if (Number.isInteger(error.status)) log.last_cli_exit = error.status;
}
process.exitCode = log.test_exit = log.status === 'passed' ? 0 : 1;
console.log('FRAMEGATE_LINKS '+JSON.stringify(log));
