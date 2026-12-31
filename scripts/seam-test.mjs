// Exercise both real writers and readers. No application helpers are imported.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const script = fileURLToPath(import.meta.url)
export const ROOT = dirname(dirname(script))
const PIXELS = 160 * 90, SCALE = PIXELS * 255
const FLAGS = ['--jsonl', '--strict-decode', '--scan-motion']
export const PROFILE = {
  name: 'exact-distances', width: 160, height: 90, fps: 30, duration_min: .98,
  duration_max: 1.02, max_bytes: 1_000_000, video_codec: 'ffv1', pixel_format: 'gray',
  audio_policy: 'forbid', motion_min: .02, seam_max: .015,
}
export const extended = { ...PROFILE, name: '新品 🐰\u2028片段\u2029样例', '1': 'note' }
const V1 = {
  native: '56f772a89ebb83ccc097d57482bcef74453e739537b79afe6445d491b99fa1f6',
  node: 'f2ab63b3eed6ef7e0788be18d38a46b5710458e4cabe5a42c38153f4fc589422',
}

export const hash = bytes => createHash('sha256').update(bytes).digest('hex')
export function history(writer) {
  const bytes = gunzipSync(readFileSync(join(dirname(script), 'seam-fixtures', writer + '-v1.jsonl.gz')))
  assert.equal(hash(bytes), V1[writer], 'historical fixture changed')
  return bytes
}

export function withWork(test) {
  const work = mkdtempSync(join(resolve(tmpdir()), 'framegate-seam-'))
  try { return test(work) } finally { rmSync(work, { recursive: true, force: true }) }
}

export function run([exe, ...args], { status = 0, input, label = '', cwd, env } = {}) {
  const r = spawnSync(exe, args, { cwd, env, input, timeout: 180_000, windowsHide: true, maxBuffer: 64 << 20 })
  if (r.error) throw r.error
  assert.equal(r.status, status, [label, basename(exe), r.status, r.stderr.subarray(-800)].join(' '))
  return r.stdout
}

export function endpoints(root, exe = join(root, 'dist', process.platform === 'win32' ? 'framegate.exe' : 'framegate')) {
  return {
    writers: { native: [exe], node: [process.execPath, join(root, 'scripts/preflight.mjs')] },
    readers: { native: [exe, '--replay'], node: [process.execPath, join(root, 'scripts/replay.mjs')] },
  }
}

// Split only on physical line endings. U+2028 and U+2029 are legal inside strings.
export const lines = bytes => new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes).replace(/\r?\n$/, '').split(/\r?\n/)
export const receipts = seq => seq.map(line => {
  const { index, report } = JSON.parse(line)
  return { index, verified: true, passed: report.passed }
})

function plane(total) {
  const full = Math.floor(total / 255)
  const pixels = Buffer.alloc(PIXELS).fill(255, 0, full)
  pixels[full] = total % 255
  return pixels
}

function lossless(path, frames) {
  const input = Buffer.concat(frames)
  run(['ffmpeg', '-nostdin', '-n', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray',
    '-s', '160x90', '-r', '30', '-i', 'pipe:0', '-c:v', 'ffv1', '-level', '3', '-threads:v', '1',
    '-pix_fmt', 'gray', '-fflags', '+bitexact', '-flags:v', '+bitexact', path], { input })
  const decoded = run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', path, '-map', '0:v:0',
    '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1'])
  assert(decoded.equals(input), 'lossless decode changed ' + basename(path))
  return decoded
}

export function samples(work) {
  const cases = []
  for (const kind of ['seam', 'motion', 'second']) {
    for (const offset of [-1, 0, 1]) {
      const frames = Array(30).fill(Buffer.alloc(PIXELS))
      frames[7] = kind === 'motion' ? plane(73440 + offset) : Buffer.alloc(PIXELS, 128)
      frames[14] = kind === 'seam' ? Buffer.alloc(PIXELS, 64) : plane(73440 + offset)
      if (kind === 'seam') frames[29] = plane(55080 + offset)
      const path = join(work, kind + '-' + (offset + 1) + '.mkv')
      const decoded = lossless(path, frames)
      // First plane is black, so each pixel's absolute distance is its own value.
      const sums = frames.map((_, i) => decoded.subarray(i * PIXELS, (i + 1) * PIXELS).reduce((x, y) => x + y, 0))
      const [peak, second] = [...sums].sort((a, b) => b - a)
      cases.push({ path, sums: [peak, second, sums.at(-1)] })
    }
  }
  return cases
}

// Independent binary64 reference for integer distances in [0, denominator].
// Normalize the rational with integer shifts, round once to nearest, ties to even.
function fraction(sum, denominator = SCALE) {
  if (!sum) return 0
  let a = BigInt(sum), bits = 52
  const b = BigInt(denominator)
  while (a < b) { a <<= 1n; bits++ }
  const scaled = a << 52n, twice = 2n * (scaled % b)
  let q = scaled / b
  if (twice > b || (twice === b && (q & 1n))) q++
  return Number(q) * 2 ** -bits
}

function adjacent(value, step = 1n) {
  const bytes = Buffer.alloc(8)
  bytes.writeDoubleBE(value)
  bytes.writeBigUInt64BE(bytes.readBigUInt64BE() + step)
  return bytes.readDoubleBE()
}

function oracle(sums, { motion_min: low, seam_max: high }, version) {
  const scores = sums.map(n => version === 1 ? n / PIXELS / 255 : fraction(n))
  const [peak, second, seam] = scores, errors = []
  if (low && peak < low) errors.push('frame.motion')
  if (high && seam > high) errors.push('frame.seam')
  if (low && peak >= low && low > second) errors.push('frame.isolated')
  return { scores, errors, passed: errors.length === 0 }
}

function validate(seq, cases, profile, version) {
  assert.equal(seq.length, cases.length)
  return seq.map((line, i) => {
    const r = JSON.parse(line), { data, report } = r, { scan } = data
    assert(line.startsWith('{"version":' + version + ','), 'wrong version spelling')
    // Hash the actual writer bytes. Reserializing would reorder numeric metadata.
    const suffix = ',"digest":"' + r.digest + '"}'
    assert(line.endsWith(suffix))
    assert.equal(hash(line.slice(0, -suffix.length) + '}'), r.digest, 'writer digest mismatch')
    assert.deepEqual([r.version, r.index, r.strictDecode], [version, i + 1, true])
    assert.deepEqual([data.profile, report.profile], [profile, profile.name])
    assert.deepEqual([scan.count, scan.width, scan.height], [30, 160, 90])
    const scores = [report.motion_delta, scan.second_delta, report.seam_delta]
    const errors = report.findings.filter(f => f.level === 'error').map(f => f.code)
    assert.deepEqual({ scores, errors, passed: report.passed }, oracle(cases[i].sums, profile, version))
    assert.equal(data.probe.second_delta, scan.second_delta)
    return r
  })
}

export function inspect(cmd, work, label, cases, profile, version) {
  const spec = join(work, 'profile.json'), evidence = join(work, label + '.jsonl')
  // Keep numeric metadata last on disk. JSON.stringify moves it first in Node.
  const { '1': note, ...rest } = profile
  const body = JSON.stringify(rest)
  writeFileSync(spec, note === undefined ? body : body.slice(0, -1) + ',"1":' + JSON.stringify(note) + '}')
  const reject = cases.some(c => !oracle(c.sums, profile, version).passed)
  const raw = run([...cmd, ...FLAGS, '--evidence', evidence, spec, ...cases.map(c => c.path)],
    { status: reject ? 2 : 0, label })
  const bytes = readFileSync(evidence)
  const records = validate(lines(bytes), cases, profile, version)
  assert.deepEqual(lines(raw).map(JSON.parse), records.map(({ report, data }, i) =>
    ({ ...report, file: basename(cases[i].path), scan: data.scan })), label + ' stdout and evidence differ')
  return bytes
}

function resign({ digest, ...body }) {
  const packed = JSON.stringify(body)
  return packed.slice(0, -1) + ',"digest":"' + hash(packed) + '"}'
}

function change(line, edit) {
  const record = JSON.parse(line)
  edit(record)
  return resign(record)
}

function* invalid(old, fresh) {
  const line = fresh[1]
  for (const [src, version] of [[old[1], 2], [line, 1], [line, 3], [line, '2'], [line, true], [line, null]]) {
    yield ['version-' + JSON.stringify(version), resign({ ...JSON.parse(src), version })]
  }
  yield ['missing-version', change(line, r => delete r.version)]
  for (const [label, patch] of [
    ['unexpected-field', { extra: false }], ['wrong-strict-type', { strictDecode: 'true' }], ['wrong-index', { index: 0 }],
  ]) yield [label, resign({ ...JSON.parse(line), ...patch })]
  yield ['changed-verdict', change(line, r => { r.report.passed = !r.report.passed })]
  yield ['one-ulp-report', change(line, r => { r.report.seam_delta = adjacent(.015) })]
  yield ['stale-digest', line.replace('"version":2', '"version":1')]
  yield ['duplicate-version', '{"version":1,' + line.slice(1)]
  yield ['non-increasing', line + '\n' + old[1]]

  // Change version across the exact peak and runner-up boundaries in both directions.
  for (const i of [4, 7]) {
    for (const [src, version] of [[old, 2], [fresh, 1]]) {
      yield ['line-' + (i + 1) + '-as-v' + version, resign({ ...JSON.parse(src[i]), version })]
    }
  }
  for (const [src, version] of [[old, 1], [fresh, 2]]) {
    const label = 'v' + version + '-'
    const next = version === 1 ? 73442 / PIXELS / 255 : fraction(73442)
    for (const key of ['probe', 'scan']) {
      yield [label + key + '-only', change(src[8], r => { r.data[key].second_delta = next })]
    }
    yield [label + 'off-grid', change(src[8], ({ data }) => {
      data.probe.second_delta = data.scan.second_delta = adjacent(data.scan.second_delta)
    })]
  }
  yield ['v2-missing-scan', change(fresh[7], r => delete r.data.scan)]
  yield ['v2-missing-runner-up', change(fresh[7], r => delete r.data.probe.second_delta)]
  yield ['v2-wrong-frame-size', change(fresh[7], r => r.data.frames.forEach(f => f.pop()))]
  for (const [key, value] of [['count', 31], ['width', 159]]) {
    yield ['v2-scan-' + key, change(fresh[7], r => { r.data.scan[key] = value })]
  }
}

const distance = ([a, b]) => a.reduce((sum, x, i) => sum + Math.abs(x - b[i]), 0)

function threeFrames(cmd, work, writer, path, full) {
  const spec = join(work, 'short-profile.json'), proof = join(work, writer + '-short-' + full + '.jsonl')
  writeFileSync(spec, JSON.stringify({ ...PROFILE, duration_min: .095, duration_max: .11 }))
  const flags = full ? FLAGS : ['--strict-decode', '--jsonl']
  const row = JSON.parse(run([...cmd, ...flags, '--evidence', proof, spec, path]))
  const r = JSON.parse(readFileSync(proof)), { data, report } = r
  const pixels = full ? PIXELS : 32 * 18
  assert.deepEqual(data.frames.map(f => f.length), [pixels, pixels, pixels])
  assert.deepEqual(data.frames[0], data.frames[2])
  // FFmpeg can dither the 32 x 18 resize, so measure the actual retained planes.
  const score = fraction(distance(data.frames), pixels * 255)
  assert.deepEqual([r.version, report.passed, report.motion_delta, report.seam_delta], [2, true, score, 0])
  assert(!('second_delta' in data.probe))
  if (full) {
    assert.deepEqual([data.scan.count, data.scan.second_delta, row.scan], [3, 0, data.scan])
    delete row.scan
  } else {
    assert(!('scan' in data) && !('scan' in row))
  }
  assert.deepEqual(row, { ...report, file: basename(path) })
  return r
}

function* traceInvalid(line, three) {
  // Both retained noninitial sums exceed 45,900. A lower runner-up is impossible.
  yield ['runner-up-below-both', change(line, ({ data }) => {
    data.probe.second_delta = data.scan.second_delta = fraction(45900)
  })]
  yield ['three-frame-runner-up', change(three, r => { r.data.scan.second_delta = fraction(1) })]
  yield ['unmarked-full-planes', change(line, ({ data }) => { delete data.scan; delete data.probe.second_delta })]
  const invalidScan = { interior_index: 100, active_steps: 31, longest_hold: 31, hold_start: 42, step_p90: -1, peak_tile: 2 }
  for (const [key, value] of Object.entries(invalidScan)) {
    yield ['invalid-' + key, change(line, r => { r.data.scan[key] = value })]
  }
  for (const [label, delta] of [['fractional', .5], ['negative', -1], ['overflow', 128]]) {
    yield [label + '-gray', change(line, r => {
      for (const f of r.data.frames) f[f.length - 1] += delta
    })]
  }
}

function test(work) {
  const { writers, readers } = endpoints(ROOT)
  const cases = samples(work), short = join(work, 'three.mkv'), proof = join(work, 'replay.jsonl')
  lossless(short, [Buffer.alloc(PIXELS), Buffer.alloc(PIXELS, 128), Buffer.alloc(PIXELS)])
  const counts = { generated: cases.length + 1, inspected: 0, replayed: 0, rejected_invalid: 0 }

  function replay(seq) {
    writeFileSync(proof, seq.join('\n'))
    const expected = receipts(seq)
    for (const [name, cmd] of Object.entries(readers)) {
      const rows = lines(run([...cmd, proof])).map(JSON.parse)
      assert.deepEqual(rows, expected, 'replay ' + name)
      counts.replayed += rows.length
    }
  }

  function reject(writer, variants) {
    for (const [label, bad] of variants) {
      writeFileSync(proof, bad + '\n')
      for (const [name, cmd] of Object.entries(readers)) {
        const test = [writer, name, label].join(' ')
        const out = run([...cmd, proof], { status: 2, label: test })
        // In the ordering test the first row is valid and was already emitted.
        // Neither reader may issue a receipt for the bad row.
        if (label === 'non-increasing') {
          assert.deepEqual(lines(out).map(JSON.parse), receipts([bad.split('\n')[0]]), test)
        } else {
          assert.equal(out.length, 0, test)
        }
        counts.rejected_invalid++
      }
    }
  }

  for (const [writer, cmd] of Object.entries(writers)) {
    function current(label, subset, profile) {
      const seq = lines(inspect(cmd, work, writer + label, subset, profile, 2))
      counts.inspected += seq.length
      return seq
    }
    const old = lines(history(writer))
    validate(old, cases, PROFILE, 1)
    const fresh = current('', cases, PROFILE)
    const mixed = old.map((line, i) => i % 2 ? fresh[i] : line)
    for (const seq of [old, fresh, mixed]) replay(seq)
    // Positive controls for the same serializer used by the invalid records.
    replay([resign(JSON.parse(old[1])), resign(JSON.parse(fresh[4]))])
    reject(writer, invalid(old, fresh))
    const unicode = inspect(cmd, work, writer + '-unicode', cases.slice(0, 1), extended, 2).toString('utf8')
    counts.inspected++
    replay([unicode.replace(/(?:\r?\n)*$/, '\r\n')])
    reject(writer, [['metadata-digest', unicode.replaceAll('"note"', '"edit"')]])

    const [full, sample] = [true, false].map(mode => threeFrames(cmd, work, writer, short, mode))
    counts.inspected += 2
    for (const [version, seq] of [[1, old], [2, fresh]]) {
      const line = change(seq[0], r => { r.data.profile.motion_min = .01 })
      const three = resign({ ...full, version, index: 2 })
      const quick = { ...sample, version, index: 3 }
      if (version === 1) {
        const frames = sample.data.frames
        quick.report = { ...sample.report, motion_delta: distance(frames) / frames[0].length / 255 }
      }
      replay([line, three, resign(quick)])
      reject(writer + ' v' + version, traceInvalid(line, three))
      console.log(writer, 'v' + version, 'seam/peak/runner-up (-1, =, +1)', JSON.stringify(receipts(seq).map(r => r.passed)))
    }

    for (const [label, patch, subset] of [
      ['tight-seam', { seam_max: adjacent(.015, -1n) }, [cases[1]]],
      ['tight-motion', { motion_min: adjacent(.02) }, [cases[4], cases[7]]],
      ['off-seam', { seam_max: 0 }, [cases[2]]],
      ['off-motion', { motion_min: 0 }, [cases[3], cases[6]]],
    ]) replay(current(label, subset, { ...PROFILE, ...patch }))
  }
  assert.deepEqual(counts, { generated: 10, inspected: 36, replayed: 168, rejected_invalid: 220 })
  console.log('Migration checks', JSON.stringify(counts))
}

if (import.meta.main ?? (process.argv[1] && realpathSync(process.argv[1]) === realpathSync(script))) withWork(test)
