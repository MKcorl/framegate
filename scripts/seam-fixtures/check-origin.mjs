// Optional rebuild from two fixed local Git commits. The checkout is never changed.
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import {
  ROOT, PROFILE, endpoints, extended, hash, history, inspect, lines, receipts, run, samples, withWork,
} from '../seam-test.mjs'

const REFS = {
  main: 'dcf84ef5e1640e76082928e7515c35a7ce22c50d',
  preview: '78d58289475cc5a4ae2da446fa4d2cf7419cf7de',
}

function inside(root, path) {
  const rel = relative(root, path)
  assert(rel && !isAbsolute(rel) && !rel.startsWith('..'), 'path outside temporary build')
  return path
}

// Read only build inputs from local blobs. No checkout filters, archives, or historical build scripts.
function extract(repo, ref, target) {
  const env = { ...process.env, GIT_NO_LAZY_FETCH: '1', GIT_ALLOW_PROTOCOL: '', GIT_TERMINAL_PROMPT: '0' }
  const git = (args, input) => run(['git', '--no-replace-objects', '-C', repo, ...args], { env, input })
  assert.equal(git(['rev-parse', '--verify', ref + '^{commit}']).toString().trim(), ref)
  const files = []
  for (const entry of git(['ls-tree', '-r', '-z', '--full-tree', ref]).toString().split('\0')) {
    if (!entry) continue
    const [meta, name] = entry.split('\t')
    if (!/^(?:moon\.mod|(?:[\w-]+\/)*moon\.pkg|[\w./-]+\.mbt|README\.mbt\.md|scripts\/(?:preflight|replay)\.mjs)$/.test(name)) continue
    assert.match(meta, /^100(?:644|755) blob [a-f0-9]{40}$/)
    files.push({ id: meta.split(' ')[2], path: inside(target, resolve(target, name)) })
  }
  const batch = git(['cat-file', '--batch'], files.map(f => f.id + '\n').join(''))
  let offset = 0
  for (const { id, path } of files) {
    const end = batch.indexOf(10, offset)
    assert(end > offset)
    const header = batch.toString('ascii', offset, end)
    assert.match(header, new RegExp('^' + id + ' blob [0-9]+$'))
    offset = end + 1 + Number(header.split(' ')[2])
    assert.equal(batch[offset], 10, 'truncated Git blob')
    mkdirSync(dirname(path), { recursive: true })
    writeFileSync(path, batch.subarray(end + 1, offset++), { flag: 'wx' })
  }
  assert.equal(offset, batch.length)
}

function build(repo, work, name, ref) {
  const cwd = join(work, name)
  extract(repo, ref, cwd)
  run(['moon', 'build', '--target', 'js'], { cwd })
  if (name === 'main') {
    const { writers, readers } = endpoints(cwd)
    return { writers: { node: writers.node }, readers: { node: readers.node } }
  }
  const env = { ...process.env }
  if (process.platform === 'win32' && process.env.MOON_CC === undefined) env.MOON_CC = 'cl.exe'
  const output = run(['moon', 'build', 'cmd/native', '--target', 'native', '--release',
    '--output-json', '-j', '2'], { cwd, env })
  const artifacts = lines(output).filter(line => line.startsWith('{')).map(JSON.parse)
    .filter(m => m.$message_type === 'artifact' && m.target_backend === 'native' && m.package === 'MKcorl/framegate/cmd/native')
  assert.equal(artifacts.length, 1, 'expected one native CLI artifact')
  return endpoints(cwd, inside(join(cwd, '_build'), resolve(cwd, artifacts[0].path)))
}

function verify(work, repo, exact) {
  const cases = samples(work), current = endpoints(ROOT), oldReaders = {}
  const report = { refs: REFS, versions: {}, v1: {}, v2_refusals: [], extended_profile: {} }
  for (const cmd of [['ffmpeg', '-version'], ['ffprobe', '-version'], [process.execPath, '-v'], ['moonc', '-v']]) {
    report.versions[cmd[0] === process.execPath ? 'node' : cmd[0]] = lines(run(cmd))[0]
  }
  for (const [name, ref] of Object.entries(REFS)) {
    const { writers, readers } = build(repo, work, name, ref)
    for (const [kind, cmd] of Object.entries(writers)) {
      const key = name + '-' + kind
      const bytes = inspect(cmd, work, key, cases, PROFILE, 1)
      const same = bytes.equals(history(kind))
      assert(same || !exact, key + ' differs from capture')
      const output = run([...readers[kind], join(work, key + '.jsonl')], { label: key })
      const verified = lines(output).map(JSON.parse)
      assert.deepEqual(verified, receipts(lines(bytes)), 'v1 replay')
      report.v1[key] = { sha256: hash(bytes), exact: same, replayed: verified.length }
      oldReaders[key] = readers[kind]

      // Each historical writer emits its own Unicode and numeric metadata record.
      const plus = key + '-unicode', readersNow = {}
      const extra = inspect(cmd, work, plus, cases.slice(0, 1), extended, 1)
      for (const [reader, argv] of Object.entries(current.readers)) {
        readersNow[reader] = JSON.parse(run([...argv, join(work, plus + '.jsonl')], { label: plus }))
        assert.deepEqual(readersNow[reader], { index: 1, verified: true, passed: true })
      }
      report.extended_profile[key] = { sha256: hash(extra), readers: readersNow }
    }
  }
  for (const [kind, cmd] of Object.entries(current.writers)) {
    const name = 'candidate-' + kind
    inspect(cmd, work, name, cases, PROFILE, 2)
    for (const [old, reader] of Object.entries(oldReaders)) {
      const output = run([...reader, join(work, name + '.jsonl')], { status: 2, label: name + ' ' + old })
      assert.equal(output.length, 0, 'old reader unexpectedly produced verification rows')
      report.v2_refusals.push([kind, old])
    }
  }
  return report
}

const { values } = parseArgs({ options: { exact: { type: 'boolean' }, repo: { type: 'string' }, help: { type: 'boolean' } } })
if (values.help) {
  console.log('Usage: node scripts/seam-fixtures/check-origin.mjs [--exact] [--repo LOCAL_CHECKOUT]')
} else {
  const report = withWork(work => verify(work, resolve(values.repo ?? ROOT), values.exact))
  console.log(JSON.stringify(report, null, 2))
}
