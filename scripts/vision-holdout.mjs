// Original procedural, synthetic controls. Decisions describe the authored scene,
// never the response of an image-analysis implementation.
import { createHash } from 'node:crypto'
import { pathToFileURL } from 'node:url'

const W = 160, H = 90, P = W * H, seed = 0x37be89ad
const sha = data => createHash('sha256').update(data).digest('hex')

// Stateless counter noise. Changing generation order leaves all other pixels intact.
function grain(i, amplitude) {
  let a = Math.imul(i ^ seed, 0x7feb352d)
  a = Math.imul(a ^ (a >>> 16), 0x846ca68b)
  return ((a ^ (a >>> 15)) >>> 0) % (2 * amplitude + 1) - amplitude
}

// Four quadratic arcs. Position and tangent match at every join, including wrap.
function wave(t, n) {
  const q = n / 4, k = Math.floor(t / q) % 4
  const u = k % 2 ? q - t % q : t % q
  return (k < 2 ? 1 : -1) * u * (2 * q - u) / (q * q)
}

const ramp = (x, y) => 48 + Math.floor((3 * x + 2 * y) / 5)
function veranda(x, y) {
  if (y >= 68) return (Math.floor(x / 16) + Math.floor(y / 7)) % 2 ? 90 : 113
  if (x % 40 < 5 || y < 5 || y >= 63) return 65
  return y < 39 ? 189 - y : 108 + (x % 13)
}

const orbit = (t, n, r) => [80 + Math.round(27 * wave(t, n)),
  45 + Math.round(16 * wave(t + n / 4, n)), r]
const lap = (t, n) => [orbit(t, n, 12)]
const pair = (t, n) => [orbit(t, n, 10), orbit(t + n / 2, n, 7)]
const tiny = (t, n) => [orbit(t, n, 4)]
const slide = t => [[26 + 4 * t, 44, 13]]
const reverse = (t, n) => [[32 + Math.round(t * (n - t) / 2), 42, 14]]
const still = () => []
const steady = () => 0
const flash = t => t === 6 ? 49 : 0
const edge = (t, n) => t === 0 || t === n - 1 ? 47 : 0
const dim = t => t >= 10 && t <= 12 ? -35 : 0
const slow = (t, n) => Math.round(22 * wave(t, n))

function render(n, { bg = veranda, path = still, light = steady, noise = 0,
  cut, belt, lamp, snow, gain }) {
  const raw = Buffer.alloc(P * n)
  for (let t = 0; t < n; ++t) {
    const paint = cut && t >= n / 2 ? ramp : bg
    const discs = path(t, n), exposure = light(t, n)
    for (let y = 0; y < H; ++y) for (let x = 0; x < W; ++x) {
      const i = t * P + y * W + x
      let p = paint(x, y)
      if (x >= 34 && x < 126 && y >= 32 && y < 58) {
        if (belt) p = ((x - 2 * t + 96) % 32) < 12 ? 188 : 54
        if (lamp && t >= 8 && t < 11) p += 51
        if (snow) p = 122 + grain(i, 74)
      }
      for (const [cx, cy, r] of discs) {
        const dx = x - cx, dy = y - cy, d = dx * dx + dy * dy
        if (d <= r * r) p = d > (r - 2) ** 2 ? 43 : dx + dy < 0 ? 198 : 88
      }
      p = gain ? Math.round(p * (100 + exposure) / 100) : p + exposure
      if (noise) p += grain(i, noise)
      if (p < 0 || p > 255) throw new Error('invalid luminance')
      raw[i] = p
    }
  }
  return raw
}

export function cases() {
  const rows = []
  function add(id, n, flicker, seam, motion, scene) {
    rows.push({ id, raw: render(n, scene), flicker, seam, motion })
  }
  add('H01', 24, false, false, false, {})
  add('H02', 28, false, false, true,  { path: lap })
  add('H03', 20, true,  false, false, { bg: ramp, light: flash })
  add('H04', 24, false, true,  false, { cut: true })
  add('H05', 24, false, true,  true,  { bg: ramp, path: slide })
  add('H06', 32, true,  false, false, { light: t => t % 4 < 2 ? 23 : -23 })
  add('H07', 28, false, false, false, { light: slow })
  add('H08', 32, false, false, false, { bg: ramp, noise: 35 })
  add('H09', 24, true,  false, true,  { path: lap, light: edge })
  add('H10', 32, false, false, true,  { belt: true, noise: 13 })
  add('H11', 24, false, true,  true,  { belt: true })
  add('H12', 22, false, false, false, { lamp: true })
  add('H13', 24, false, true,  true,  { bg: ramp, path: reverse })
  add('H14', 28, null,  false, false, { bg: ramp, light: t => t - 14 })
  add('H15', 24, true,  false, false, { light: dim, gain: true })
  add('H16', 24, false, false, true,  { bg: ramp, path: tiny })
  add('H17', 28, true,  false, false, { noise: 14, light: edge })
  add('H18', 24, true,  true,  true,  { path: slide, noise: 8, light: flash })
  add('H19', 24, true,  true,  false, { cut: true, gain: true, light: dim })
  add('H20', 16, false, false, false, { bg: () => 120 })
  add('H21', 32, false, false, true,  { path: pair })
  add('H22', 24, true,  true,  true,  { path: reverse, noise: 9, light: edge })
  add('H23', 32, false, false, true,  { bg: ramp, belt: true, light: slow })
  add('H24', 24, false, false, false, { snow: true })
  return rows
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const records = cases().map(({ id, raw, flicker, seam, motion }) => ({
    id, frames: raw.length / P, sha256: sha(raw), flicker, seam, motion
  }))
  const lock = { width: W, height: H, format: 'gray8', seed, records }
  process.stdout.write(JSON.stringify(lock, null, 2) + '\n')
}
